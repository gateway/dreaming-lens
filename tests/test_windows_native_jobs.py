"""Native Windows state ACL and SQLite sidecar acceptance; no credentials/network.

python -m pytest tests/test_job_entrypoints.py tests/test_windows_native_jobs.py
"""

import sys
from pathlib import Path

import pytest
from entrypoint_helpers import dispatches, powershell_environment
from entrypoint_helpers import entrypoint as entrypoint
from test_windows_native_setup import invoke, quote_ps

from openai_tools.accounting import AccountingStore
from openai_tools.storage import private_directory
from openai_tools.windows_paths import check_paths

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="requires native Windows x64")


def test_native_private_acl_inheritance_and_unsafe_sqlite_sidecar(entrypoint):
    call, _, environment, root, _ = entrypoint
    job = call("jobs", "submit", "generate", "--prompt", "offline", "--output-dir", root / "art")
    call("jobs", "watch", job["job_id"], key=False)
    state = Path(environment["OPENAI_TOOLS_HOME"])
    check_paths([(path, True) for path in (state, *state.rglob("*"))])
    original = root / "original.txt"
    original.write_bytes(b"preserve-original")
    sidecar = state / "jobs/jobs.sqlite3-journal"
    sidecar.hardlink_to(original)
    report = call("jobs", "status", job["job_id"], key=False, code=1)
    assert "Windows paths" in report["message"]
    assert original.read_bytes() == b"preserve-original"
    assert len(dispatches(environment)) == 1


def test_native_unsafe_existing_ledger_acl_is_refused_without_repair(entrypoint):
    call, _, environment, root, _ = entrypoint
    call("accounting", "status", key=False)
    ledger = Path(environment["OPENAI_TOOLS_HOME"]) / "accounting.sqlite3"
    before = ledger.read_bytes()
    script = root / "fixture-acl.ps1"
    script.write_text(
        "$ErrorActionPreference = 'Stop'\n$p = " + quote_ps(ledger) + "\n"
        "$acl = Get-Acl -LiteralPath $p\n"
        "$sid = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-545')\n"
        "$rule = New-Object Security.AccessControl.FileSystemAccessRule($sid, 'Read', 'Allow')\n"
        "$acl.AddAccessRule($rule)\nSet-Acl -LiteralPath $p -AclObject $acl\n",
        encoding="utf-8-sig",
    )
    result = invoke(script, powershell_environment())
    assert result.returncode == 0, result.stdout + result.stderr
    assert "permissions" in call("accounting", "status", key=False, code=1)["message"]
    assert ledger.read_bytes() == before
    assert not dispatches(environment)


def test_native_readable_parent_allows_private_child_but_not_inherited_database(entrypoint):
    _, _, environment, root, _ = entrypoint
    parent = root / "readable parent"
    private_directory(parent)
    script = root / "readable-parent.ps1"
    script.write_text(
        "$ErrorActionPreference = 'Stop'\n$p = " + quote_ps(parent) + "\n"
        "$acl = Get-Acl -LiteralPath $p\n"
        "$sid = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-545')\n"
        "$rule = New-Object Security.AccessControl.FileSystemAccessRule("
        "$sid, 'ReadAndExecute', 'ContainerInherit, ObjectInherit', 'None', 'Allow')\n"
        "$acl.AddAccessRule($rule)\nSet-Acl -LiteralPath $p -AclObject $acl\n",
        encoding="utf-8-sig",
    )
    result = invoke(script, powershell_environment())
    assert result.returncode == 0, result.stdout + result.stderr
    check_paths([(parent, False)])
    child = parent / "private child café 日本語"
    private_directory(child)
    check_paths([(child, True)])
    (child / "inherited.txt").write_text("synthetic private data")
    check_paths([(child / "inherited.txt", True)])
    with pytest.raises(ValueError, match="permissions"):
        AccountingStore(parent / "must-not-create.sqlite3")
    assert not (parent / "must-not-create.sqlite3").exists()
    assert not dispatches(environment)


def test_native_runtime_acl_validation_and_creation_launch_no_processes(entrypoint, monkeypatch):
    import subprocess
    import time

    from openai_tools import cli

    _, _, environment, root, _ = entrypoint

    def forbidden(*args, **kwargs):
        pytest.fail("Runtime ACL validation must not start PowerShell or another process")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setenv("OPENAI_TOOLS_HOME", environment["OPENAI_TOOLS_HOME"])
    monkeypatch.delenv("OPENAI_TOOLS_ACCOUNTING_DB", raising=False)
    monkeypatch.delenv("OPENAI_TOOLS_JOBS_DIR", raising=False)
    started = time.monotonic()
    assert cli.main(["doctor"]) == 0
    state = root / "runtime state"
    private_directory(state)
    AccountingStore(state / "ledger.sqlite3")
    for _ in range(20):
        check_paths([(state, True), (state / "ledger.sqlite3", True)])
    print(f"Native doctor, creation and repeated ACL checks: {time.monotonic() - started:.3f}s")


def test_native_open_during_concurrent_sqlite_journal_creation_and_deletion(entrypoint):
    import sqlite3
    import threading

    _, _, _, root, _ = entrypoint
    database = root / "concurrent state/ledger.sqlite3"
    AccountingStore(database)
    ready = threading.Event()
    failures = []

    def writer():
        connection = sqlite3.connect(database, timeout=30)
        try:
            connection.execute("CREATE TABLE fixture_writes (value INTEGER)")
            connection.commit()
            ready.set()
            for index in range(100):
                connection.execute("INSERT INTO fixture_writes VALUES (?)", (index,))
                connection.commit()
        except Exception as exc:
            failures.append(type(exc).__name__)
            ready.set()
        finally:
            connection.close()

    worker = threading.Thread(target=writer)
    worker.start()
    try:
        assert ready.wait(30)
        for _ in range(30):
            assert AccountingStore(database).status()["totals"]["runs"] == 0
    finally:
        worker.join(30)
    assert not worker.is_alive() and not failures
