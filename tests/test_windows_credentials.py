"""Windows uses one native target; no personal credentials are ever accessed."""

import getpass
import json
import sys
from types import SimpleNamespace

import pytest
from test_credentials import NATIVE_BACKEND, MemoryStore

from openai_tools import cli, credential_file, credentials


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    store = MemoryStore()
    monkeypatch.setattr(credentials, "_backend", lambda: store)
    monkeypatch.setattr(credential_file, "load", lambda: pytest.fail("Windows plaintext read"))
    monkeypatch.setattr(credential_file, "save", lambda _: pytest.fail("Windows plaintext write"))
    return store


def test_native_selection_hidden_replace_presence_remove(windows, monkeypatch, capsys):
    windows.failure = True
    assert cli.main(["keys", "select", "windows"]) == 0  # selection never opens the vault
    windows.failure = False
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    values = iter(("synthetic-windows-first", "synthetic-windows-replacement"))
    monkeypatch.setattr(getpass, "getpass", lambda _: next(values))
    for _ in range(2):
        assert cli.main(["keys", "set"]) == 0
    assert windows.key == "synthetic-windows-replacement"
    assert credentials.resolve_key() == windows.key
    assert cli.main(["keys", "status"]) == 0
    output = capsys.readouterr()
    assert "synthetic-windows" not in output.out + output.err
    report = json.loads(output.out.splitlines()[-1])
    assert report["storage"] == "windows"
    assert report["stored_key"] == "present"
    assert "UNENCRYPTED" not in output.err
    for _ in range(2):
        assert cli.main(["keys", "remove"]) == 0
    assert windows.key is None
    assert cli.main(["keys", "status"]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["stored_key"] == "absent"


@pytest.mark.parametrize("storage", ["file", "keychain"])
def test_windows_refuses_other_storage_without_access(windows, capsys, storage):
    assert cli.main(["keys", "select", storage]) == 1
    assert "Windows Credential Manager" in capsys.readouterr().err


def test_environment_and_explicit_precedence_even_when_vault_unavailable(windows, monkeypatch):
    windows.failure = True
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-windows-environment")
    assert credentials.resolve_key() == "synthetic-windows-environment"
    assert credentials.resolve_key("synthetic-explicit") == "synthetic-explicit"
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with pytest.raises(credentials.CredentialError, match="Invalid"):
        credentials.resolve_key()


@pytest.mark.parametrize("operation", ["status", "set", "remove"])
def test_vault_failures_are_unknown_and_redacted(windows, monkeypatch, capsys, operation):
    windows.failure = True
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr(getpass, "getpass", lambda _: "synthetic-windows-new")
    assert cli.main(["keys", operation]) == 1
    output = capsys.readouterr()
    assert "sentinel" not in output.out + output.err
    assert "synthetic-windows" not in output.out + output.err
    assert "unknown" in output.out + output.err
    if operation == "status":
        assert json.loads(output.out)["stored_key"] == "unavailable"


def test_windows_backend_is_explicit_local_machine_and_namespaced(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    for name in tuple(__import__("os").environ):
        if "KEYRING" in name or name == "KEYCHAIN_PATH":
            monkeypatch.delenv(name)
    backend = SimpleNamespace(priority=5)
    monkeypatch.setitem(
        sys.modules,
        "openai_tools.windows_credentials",
        SimpleNamespace(WindowsKeyring=lambda: backend),
    )
    assert NATIVE_BACKEND() is backend
    assert backend.persist == "local machine"
    assert credentials._service() != credentials.SERVICE


def test_single_target_backend_never_copies_or_probes_legacy_targets(monkeypatch):
    from keyring.backends.Windows import DecodingCredential

    from openai_tools.windows_credentials import WindowsKeyring

    store = {"legacy": DecodingCredential(UserName="other", CredentialBlob=b"legacy")}
    calls = []
    backend = WindowsKeyring()

    def read(target):
        calls.append(target)
        return store.get(target)

    def write(target, user, key):
        store[target] = DecodingCredential(UserName=user, CredentialBlob=key.encode("utf-16"))

    monkeypatch.setattr(backend, "_read_credential", read)
    monkeypatch.setattr(backend, "_set_password", write)
    monkeypatch.setattr(backend, "_delete_password", lambda target: store.pop(target))
    for key in ("synthetic-first", "synthetic-replacement"):
        backend.set_password("isolated-target", "test-user", key)
        assert backend.get_password("isolated-target", "test-user") == key
        assert set(store) == {"legacy", "isolated-target"}
    with pytest.raises(credentials.CredentialError, match="different account"):
        backend.set_password("legacy", "test-user", "synthetic-new")
    with pytest.raises(credentials.CredentialError, match="different account"):
        backend.delete_password("legacy", "test-user")
    backend.delete_password("isolated-target", "test-user")
    assert set(store) == {"legacy"}
    assert all(target in {"legacy", "isolated-target"} for target in calls)


@pytest.mark.parametrize("kind", ["noninteractive", "echo", "cancel"])
def test_windows_hidden_entry_fails_closed(windows, monkeypatch, capsys, kind):
    import warnings

    monkeypatch.setattr("sys.stdin.isatty", lambda: kind != "noninteractive")

    def fail(_):
        if kind == "noninteractive":
            pytest.fail("noninteractive entry must not read")
        if kind == "cancel":
            raise EOFError
        warnings.warn("hidden entry unavailable", getpass.GetPassWarning, stacklevel=2)
        pytest.fail("echo fallback must not read")

    monkeypatch.setattr(getpass, "getpass", fail)
    assert cli.main(["keys", "set"]) == 1
    assert windows.key is None
    assert "error" in capsys.readouterr().err


def test_oversized_windows_replacement_retains_previous(windows):
    windows.key = "synthetic-existing"
    with pytest.raises(credentials.CredentialError, match="previous record unchanged"):
        credentials.save_key("x" * 1281)
    assert windows.key == "synthetic-existing"


def test_plaintext_adapter_itself_is_closed_on_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(credentials.CredentialError, match="unavailable on Windows"):
        credential_file.load()
    with pytest.raises(credentials.CredentialError, match="unavailable on Windows"):
        credential_file.save(credential_file.Settings("file", "synthetic"))


def test_windows_storage_choice_is_unavailable_on_posix(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(credentials.CredentialError, match="file or keychain"):
        credentials.select_storage("windows")
