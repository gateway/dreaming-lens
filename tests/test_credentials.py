"""Credential policy with an isolated in-memory store; never access personal storage."""

import getpass
import json
import os
import sys
import warnings
from types import SimpleNamespace

import pytest

from openai_tools import ImageClient, ImageError, cli, credentials

NATIVE_BACKEND = credentials._backend


class MemoryStore:
    def __init__(self):
        self.key = None
        self.failure = False

    def get_password(self, service, account):
        if self.failure:
            raise RuntimeError("onboarding-sentinel-error")
        return self.key

    def set_password(self, service, account, key):
        self.key = key
        if self.failure:
            raise RuntimeError("onboarding-sentinel-error")

    def delete_password(self, service, account):
        if self.failure:
            raise RuntimeError("onboarding-sentinel-error")
        self.key = None


@pytest.fixture
def storage(monkeypatch):
    store = MemoryStore()
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(credentials, "_backend", lambda: store)
    credentials.select_storage("keychain")
    return store


def test_hidden_setup_replacement_presence_and_removal(storage, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    values = iter(("onboarding-sentinel-A", "onboarding-sentinel-B"))
    monkeypatch.setattr(getpass, "getpass", lambda _: next(values))
    for _ in range(2):
        assert cli.main(["keys", "set"]) == 0
    assert storage.key == "onboarding-sentinel-B"
    assert cli.main(["keys", "status"]) == 0
    output = capsys.readouterr()
    assert "onboarding-sentinel" not in output.out + output.err
    report = json.loads(output.out.splitlines()[-1])
    assert report["stored_key"] == "present"
    assert report["environment_key"] is False
    assert cli.main(["keys", "remove"]) == 0
    assert cli.main(["keys", "remove"]) == 0
    assert cli.main(["keys", "status"]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["stored_key"] == "absent"
    assert storage.key is None


def test_resolution_precedence_and_no_native_lookup_for_explicit_or_environment(
    storage, monkeypatch
):
    storage.key = "onboarding-sentinel-stored"
    assert credentials.resolve_key() == storage.key
    monkeypatch.setenv("OPENAI_API_KEY", "onboarding-sentinel-env")
    storage.failure = True
    assert credentials.resolve_key() == "onboarding-sentinel-env"
    assert credentials.resolve_key("onboarding-sentinel-explicit") == "onboarding-sentinel-explicit"


@pytest.mark.parametrize(
    "invalid", ["", "   ", "bad\nheader", "bad\rheader", "bad key", "nonascii-☃"]
)
def test_invalid_higher_priority_key_never_falls_back(storage, monkeypatch, invalid):
    storage.key = "onboarding-sentinel-stored"
    with pytest.raises(credentials.CredentialError, match="Invalid"):
        credentials.resolve_key(invalid)
    monkeypatch.setenv("OPENAI_API_KEY", invalid)
    with pytest.raises(credentials.CredentialError, match="Invalid"):
        credentials.resolve_key()


def test_missing_key_preserves_library_error_contract(storage):
    with pytest.raises(ImageError, match="OPENAI_API_KEY"):
        ImageClient()


def test_storage_failure_is_not_absence_and_never_echoes_exception(storage, capsys):
    storage.failure = True
    assert cli.main(["keys", "status"]) == 1
    output = capsys.readouterr()
    assert "onboarding-sentinel" not in output.out + output.err
    assert json.loads(output.out)["stored_key"] == "unavailable"
    assert "absent" not in output.out
    with pytest.raises(ImageError, match="secure storage"):
        ImageClient()


@pytest.mark.parametrize("operation", ["set", "remove"])
def test_failed_mutations_never_report_success(storage, monkeypatch, capsys, operation):
    storage.key = "onboarding-sentinel-old"
    storage.failure = True
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr(getpass, "getpass", lambda _: "onboarding-sentinel-new")
    assert cli.main(["keys", operation]) == 1
    output = capsys.readouterr()
    assert "onboarding-sentinel" not in output.out + output.err
    assert "error" in output.err


def test_echo_fallback_is_rejected_before_reading(storage, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)

    def fallback(_):
        warnings.warn("hidden input unavailable", getpass.GetPassWarning, stacklevel=2)
        pytest.fail("must not read after echo fallback warning")

    monkeypatch.setattr(getpass, "getpass", fallback)
    assert cli.main(["keys", "set"]) == 1
    assert storage.key is None
    assert "hidden" in capsys.readouterr().err


def test_noninteractive_input_is_rejected_without_reading(storage, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    monkeypatch.setattr(getpass, "getpass", lambda _: pytest.fail("input must not be read"))
    assert cli.main(["keys", "set"]) == 1
    assert "terminal" in capsys.readouterr().err
    assert storage.key is None


@pytest.mark.parametrize(
    "arguments",
    [
        ["keys", "set", "onboarding-sentinel-misplaced"],
        ["keys", "onboarding-sentinel-misplaced"],
        ["keys", "set", "--key", "onboarding-sentinel-misplaced"],
        ["--bogus", "keys", "set", "onboarding-sentinel-misplaced"],
        ["--bogus=value", "keys", "set", "onboarding-sentinel-misplaced"],
        ["--", "keys", "set", "onboarding-sentinel-misplaced"],
    ],
)
def test_mistaken_argument_input_is_rejected_without_echoing(storage, capsys, arguments):
    with pytest.raises(SystemExit) as error:
        cli.main(arguments)
    assert error.value.code == 2
    output = capsys.readouterr()
    assert "onboarding-sentinel" not in output.out + output.err
    assert storage.key is None


@pytest.mark.parametrize("exception", [EOFError, KeyboardInterrupt])
def test_cancelled_input_keeps_existing_key(storage, monkeypatch, capsys, exception):
    storage.key = "onboarding-sentinel-old"
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)

    def cancelled(_):
        raise exception()

    monkeypatch.setattr(getpass, "getpass", cancelled)
    assert cli.main(["keys", "set"]) == 1
    assert storage.key == "onboarding-sentinel-old"
    assert "cancelled" in capsys.readouterr().err


def test_keyless_doctor_and_dry_run_never_lookup_storage(storage, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(credentials, "_backend", lambda: pytest.fail("keyless storage lookup"))
    assert cli.main(["doctor"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["stored_key"] == "not_checked"
    assert report["api_key_configured"] is False
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "offline",
                "--output-dir",
                str(tmp_path / "images"),
                "--dry-run",
            ]
        )
        == 0
    )
    assert not (tmp_path / "images").exists()
    capsys.readouterr()


@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_only_explicit_native_backend_is_used(monkeypatch, platform):
    monkeypatch.setattr(sys, "platform", platform)
    for name in tuple(os.environ):
        if "KEYRING_PROPERTY_" in name or name in (
            "KEYCHAIN_PATH",
            "PYTHON_KEYRING_BACKEND",
            "PYTHON_KEYRING_PATH",
        ):
            monkeypatch.delenv(name)
    backend = SimpleNamespace(priority=5)
    module = "macOS" if platform == "darwin" else "SecretService"
    monkeypatch.setitem(
        sys.modules, f"keyring.backends.{module}", SimpleNamespace(Keyring=lambda: backend)
    )
    assert NATIVE_BACKEND() is backend


@pytest.mark.parametrize(
    "name",
    [
        "PYTHON_KEYRING_BACKEND",
        "PYTHON_KEYRING_PATH",
        "KEYCHAIN_PATH",
        "KEYRING_PROPERTY_KEYCHAIN",
        "KEYRING_PROPERTY_SCHEME",
    ],
)
def test_native_backend_rejects_configuration_overrides(monkeypatch, name):
    monkeypatch.setenv(name, "untrusted-backend")
    with pytest.raises(credentials.CredentialError, match="overrides"):
        NATIVE_BACKEND()


def test_unsupported_secure_storage_platform(monkeypatch):
    monkeypatch.setattr(sys, "platform", "unsupported")
    with pytest.raises(credentials.CredentialError):
        NATIVE_BACKEND()


def test_failed_replacement_after_write_reports_unknown(storage, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr(getpass, "getpass", lambda _: "onboarding-sentinel-new")

    def write_then_fail(service, account, key):
        storage.key = None
        raise RuntimeError(key)

    monkeypatch.setattr(storage, "set_password", write_then_fail)
    assert cli.main(["keys", "set"]) == 1
    output = capsys.readouterr()
    assert "unknown" in output.err
    assert "onboarding-sentinel" not in output.out + output.err


@pytest.mark.parametrize("operation", ["set", "remove"])
def test_silent_storage_failure_is_detected(storage, monkeypatch, operation):
    storage.key = "onboarding-sentinel-existing"
    if operation == "set":
        monkeypatch.setattr(storage, "set_password", lambda *args: None)

        def action():
            credentials.save_key("onboarding-sentinel-new")
    else:
        monkeypatch.setattr(storage, "delete_password", lambda *args: None)
        action = credentials.remove_key
    with pytest.raises(credentials.CredentialError, match="unknown"):
        action()
