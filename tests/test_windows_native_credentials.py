"""Opt-in Windows acceptance; only UUID-namespaced synthetic keys and temporary files.

DREAMING_LENS_TEST_WINDOWS_NATIVE=1 python -m pytest tests/test_windows_native_credentials.py
No production credential target, provider call, host install or permanent ACL change.
"""

import getpass
import json
import os
import sys
import uuid
from pathlib import Path

import pytest
from test_credentials import NATIVE_BACKEND
from test_windows_native_setup import invoke, quote_ps

from openai_tools import cli, credential_file, credentials, windows_paths

pytestmark = pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("DREAMING_LENS_TEST_WINDOWS_NATIVE") != "1",
    reason="requires opt-in isolated native Windows acceptance",
)


@pytest.fixture
def vault(monkeypatch):
    target = credentials.WINDOWS_SERVICE + "/isolated-test/" + uuid.uuid4().hex
    monkeypatch.setattr(credentials, "WINDOWS_SERVICE", target)
    monkeypatch.setattr(credentials, "_backend", NATIVE_BACKEND)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    for name in tuple(os.environ):
        if "KEYRING" in name or name == "KEYCHAIN_PATH":
            monkeypatch.delenv(name)
    monkeypatch.setattr(credential_file, "load", lambda: pytest.fail("plaintext access"))
    monkeypatch.setattr(credential_file, "save", lambda _: pytest.fail("plaintext access"))
    backend = NATIVE_BACKEND()
    try:
        yield backend, target
    finally:
        # Only this randomly named test target can be removed, including collision fixtures.
        if backend._read_credential(target) is not None:
            backend._delete_password(target)


def test_native_vault_presence_hidden_replace_remove_and_no_compound(vault, monkeypatch, capsys):
    backend, target = vault
    assert cli.main(["keys", "select", "windows"]) == 0
    assert cli.main(["keys", "status"]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["stored_key"] == "absent"
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    values = iter(("synthetic-native-first", "synthetic-native-replacement"))
    monkeypatch.setattr(getpass, "getpass", lambda _: next(values))
    for _ in range(2):
        assert cli.main(["keys", "set"]) == 0
    assert credentials.resolve_key() == "synthetic-native-replacement"
    assert backend._read_credential(target)["Persist"] == 2  # CRED_PERSIST_LOCAL_MACHINE
    assert backend._read_credential(credentials.ACCOUNT + "@" + target) is None
    assert cli.main(["keys", "status"]) == 0
    output = capsys.readouterr()
    assert "synthetic-native" not in output.out + output.err
    assert json.loads(output.out.splitlines()[-1])["stored_key"] == "present"
    for _ in range(2):
        assert cli.main(["keys", "remove"]) == 0
    assert backend._read_credential(target) is None
    assert backend._read_credential(credentials.ACCOUNT + "@" + target) is None


def test_native_unexpected_account_is_not_replaced_or_migrated(vault):
    backend, target = vault
    backend._set_password(target, "isolated-other-account", "synthetic-collision")
    with pytest.raises(credentials.CredentialError, match="unknown"):
        credentials.save_key("synthetic-new")
    with pytest.raises(credentials.CredentialError, match="unknown"):
        credentials.remove_key()
    assert backend._read_credential(target)["UserName"] == "isolated-other-account"
    assert backend._read_credential("isolated-other-account@" + target) is None


@pytest.fixture
def private_files(tmp_path, monkeypatch):
    environment = {name: os.environ[name] for name in ("SYSTEMROOT", "USERPROFILE", "TEMP", "TMP")}
    private = tmp_path / "private café 日本語"
    script = Path(__file__).resolve().parents[1] / "skills/setup/scripts/windows-security.ps1"
    result = invoke(script, environment, "-Directory", private)
    assert result.returncode == 0, result.stderr
    monkeypatch.setenv("OPENAI_TOOLS_HOME", str(private / "state"))
    monkeypatch.delenv("OPENAI_TOOLS_ACCOUNTING_DB", raising=False)
    monkeypatch.delenv("OPENAI_TOOLS_JOBS_DIR", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return private, environment


def test_native_acl_doctor_and_prompt_preflight_leave_no_state(private_files, capsys):
    private, _ = private_files
    prompt = private / "brief.txt"
    prompt.write_text("A richly painted night market with lanterns over a rain-soaked canal.")
    assert cli.main(["doctor", "--output-dir", str(private / "art")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["stored_key"] == "not_checked"
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt-file",
                str(prompt),
                "--output-dir",
                str(private / "art"),
                "--dry-run",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "dry_run"
    assert sorted(p.name for p in private.iterdir()) == ["brief.txt"]


def test_native_unsafe_acl_fails_before_content_read(private_files, tmp_path, monkeypatch):
    private, environment = private_files
    prompt = private / "brief.txt"
    prompt.write_text("synthetic-private-brief")
    script = tmp_path / "unsafe-acl.ps1"
    script.write_text(
        "$ErrorActionPreference = 'Stop'\n$p = " + quote_ps(prompt) + "\n"
        "$acl = Get-Acl -LiteralPath $p\n"
        "$sid = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-545')\n"
        "$rule = New-Object Security.AccessControl.FileSystemAccessRule($sid, 'Read', 'Allow')\n"
        "$acl.AddAccessRule($rule)\nSet-Acl -LiteralPath $p -AclObject $acl\n",
        encoding="utf-8-sig",
    )
    assert invoke(script, environment).returncode == 0
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: pytest.fail("unsafe content read"))
    with pytest.raises(ValueError, match="permissions"):
        windows_paths.check_paths([(prompt, True)])


def test_native_junction_and_hardlink_fail_before_content_read(private_files, tmp_path):
    import subprocess

    private, environment = private_files
    alias = tmp_path / "junction"
    cmd = Path(environment["SYSTEMROOT"]) / "System32/cmd.exe"
    result = subprocess.run(
        [str(cmd), "/d", "/c", "mklink", "/J", str(alias), str(private)],
        env=environment,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0
    try:
        with pytest.raises(ValueError, match="reparse"):
            windows_paths.check_paths([(alias / "missing.png", False)])
    finally:
        alias.rmdir()
    original = private / "original.png"
    original.write_bytes(b"synthetic")
    linked = private / "hardlink.png"
    linked.hardlink_to(original)
    with pytest.raises(ValueError, match="Windows paths"):
        windows_paths.check_paths([(linked, False)])
