"""Default file policy uses synthetic secrets and an isolated home only."""

import json

import pytest

from openai_tools import cli, credentials


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(credentials, "_backend", lambda: pytest.fail("implicit OS access"))
    return tmp_path / ".config" / "dreaming-lens" / "credentials.json"


def test_default_file_replace_remove_and_selection(home):
    assert credentials.selected_storage() == "file"
    assert credentials.stored_key() is None
    credentials.save_key("synthetic-one")
    assert credentials.resolve_key() == "synthetic-one"
    assert home.stat().st_mode & 0o777 == 0o600
    assert home.parent.stat().st_mode & 0o777 == 0o700
    credentials.save_key("synthetic-two")
    assert credentials.resolve_key() == "synthetic-two"
    credentials.select_storage("keychain")
    assert credentials.selected_storage() == "keychain"
    credentials.select_storage("file")
    assert credentials.resolve_key() == "synthetic-two"
    credentials.remove_key()
    assert credentials.selected_storage() == "file"
    assert credentials.stored_key() is None


@pytest.mark.parametrize("unsafe", ["mode", "symlink", "directory", "hardlink", "corrupt"])
def test_unsafe_file_fails_closed(home, unsafe):
    credentials.save_key("synthetic-one")
    if unsafe == "mode":
        home.chmod(0o644)
    elif unsafe == "symlink":
        target = home.with_suffix(".old")
        home.rename(target)
        home.symlink_to(target)
    elif unsafe == "directory":
        home.parent.chmod(0o755)
    elif unsafe == "hardlink":
        home.with_suffix(".link").hardlink_to(home)
    else:
        home.write_text('{"version":1,"storage":"unknown"}')
    for action in (
        credentials.resolve_key,
        lambda: credentials.save_key("new"),
        credentials.remove_key,
    ):
        with pytest.raises(credentials.CredentialError):
            action()


def test_environment_precedence_bypasses_corrupt_settings(home, monkeypatch):
    credentials.save_key("synthetic-one")
    home.write_text("broken")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-env")
    assert credentials.resolve_key() == "synthetic-env"
    assert credentials.resolve_key("synthetic-explicit") == "synthetic-explicit"


def test_set_remove_preserve_environment_override_reporting(home, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-env")
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda _: "synthetic-file")
    for operation in ("set", "remove"):
        assert cli.main(["keys", operation]) == 0
        assert json.loads(capsys.readouterr().out)["environment_key"] is True
        assert credentials.resolve_key() == "synthetic-env"


def test_default_status_guides_legacy_without_lookup(home, capsys):
    assert cli.main(["keys", "status"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["storage"] == "file"
    assert "keys select keychain" in result["message"]
    assert not home.exists()


def test_parent_symlink_and_permissions_rejected(home):
    home.parent.parent.mkdir()
    outside = home.parent.parent / "outside"
    outside.mkdir(mode=0o700)
    home.parent.symlink_to(outside)
    with pytest.raises(credentials.CredentialError):
        credentials.save_key("synthetic-one")
    assert not list(outside.iterdir())


def test_wrong_owner_rejected(home, monkeypatch):
    credentials.save_key("synthetic-one")
    monkeypatch.setattr("os.getuid", lambda: -1)
    with pytest.raises(credentials.CredentialError):
        credentials.stored_key()


def test_atomic_failure_preserves_previous_record(home, monkeypatch):
    credentials.save_key("synthetic-old")
    before = home.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("synthetic-private-error")

    monkeypatch.setattr("os.replace", fail)
    with pytest.raises(credentials.CredentialError, match="No storage fallback"):
        credentials.save_key("synthetic-new")
    assert home.read_bytes() == before
    assert list(home.parent.iterdir()) == [home]


@pytest.mark.parametrize("key", ["x" * 16384, '"' * 8192, "\\" * 8192])
def test_oversized_serialized_key_is_rejected_before_replacement(home, key):
    credentials.save_key("synthetic-previous")
    before = home.read_bytes()
    with pytest.raises(credentials.CredentialError, match="limit; previous record unchanged"):
        credentials.save_key(key)
    assert home.read_bytes() == before
    assert credentials.resolve_key() == "synthetic-previous"
    assert list(home.parent.iterdir()) == [home]


def test_select_and_remove_os_preserve_file_key(home, monkeypatch):
    record = {"key": "synthetic-os"}

    class Backend:
        def get_password(self, service, account):
            return record["key"]

        def delete_password(self, service, account):
            record["key"] = None

    credentials.save_key("synthetic-file")
    monkeypatch.setattr(credentials, "_backend", Backend)
    credentials.select_storage("keychain")
    assert credentials.resolve_key() == "synthetic-os"
    credentials.remove_key()
    assert credentials.selected_storage() == "keychain"
    assert credentials.stored_key() is None
    credentials.select_storage("file")
    assert credentials.resolve_key() == "synthetic-file"
