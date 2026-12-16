"""Native Windows state ACL and SQLite sidecar acceptance; no credentials/network.

python -m pytest tests/test_job_entrypoints.py tests/test_windows_native_jobs.py
"""

import os
import sys
from pathlib import Path

import pytest
from entrypoint_helpers import dispatches
from entrypoint_helpers import entrypoint as entrypoint
from test_windows_native_setup import invoke, quote_ps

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
    assert invoke(script, os.environ.copy()).returncode == 0
    assert "permissions" in call("accounting", "status", key=False, code=1)["message"]
    assert ledger.read_bytes() == before
    assert not dispatches(environment)
