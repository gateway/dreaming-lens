"""Windows command enablement and process/storage policy without provider access."""

import json
import subprocess
from pathlib import Path

import pytest
from job_helpers import submit

from openai_tools import cli
from openai_tools.accounting import AccountingStore
from openai_tools.jobs import service


def test_windows_accounting_enabled_without_credentials(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setattr("openai_tools.credentials.resolve_key", lambda: pytest.fail("key read"))
    assert cli.main(["accounting", "status"]) == 0
    assert json.loads(capsys.readouterr().out)["totals"]["runs"] == 0


def test_windows_worker_launch_is_detached_and_uses_inherited_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setattr(subprocess, "DETACHED_PROCESS", 8, raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-offline")
    launched = []
    monkeypatch.setattr(service.subprocess, "Popen", lambda *a, **kw: launched.append((a, kw)))
    assert (
        cli.main(
            [
                "jobs",
                "submit",
                "generate",
                "--prompt",
                "offline",
                "--output-dir",
                str(tmp_path / "art"),
            ]
        )
        == 0
    )
    record = json.loads(capsys.readouterr().out)
    args, options = launched[0]
    assert options.get("creationflags") == 520
    assert not options.get("start_new_session", False)
    assert "synthetic-offline" not in repr(args)
    assert options["stdin"] == options["stdout"] == options["stderr"] == subprocess.DEVNULL
    assert record["state"] == "queued"


def test_windows_database_checks_sidecars_before_sqlite(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.platform", "win32")
    outside = tmp_path / "original"
    outside.write_text("retained")
    db = tmp_path / "ledger.sqlite3"
    Path(str(db) + "-journal").symlink_to(outside)
    with pytest.raises(ValueError, match="reparse"):
        AccountingStore(db)
    assert not db.exists()
    assert outside.read_text() == "retained"


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_watch_accepts_sqlite_sidecar_disappearing_before_acl_lookup(
    tmp_path, monkeypatch, capsys, suffix
):
    from openai_tools import windows_paths
    from openai_tools.jobs.store import JobStore

    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    JobStore(root).update(job["job_id"], state="interrupted")
    sidecar = root / ("jobs.sqlite3" + suffix)
    sidecar.write_bytes(b"synthetic sidecar removed by commit")
    observed = []

    def permissions(paths):
        for path, _ in paths:
            if path == sidecar:
                observed.append(path)
                sidecar.unlink()
                raise FileNotFoundError(2, "synthetic concurrent sidecar deletion", str(path))

    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setattr(windows_paths, "check_permissions", permissions)
    assert cli.main(["jobs", "watch", job["job_id"], "--jobs-dir", str(root)]) == 0
    assert observed == [sidecar] and not sidecar.exists()
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["state"] == "interrupted"


@pytest.mark.parametrize(
    "code,target", [(5, "sidecar"), (32, "sidecar"), (3, "sidecar"), (2, "parent")]
)
def test_sidecar_checks_do_not_hide_other_acl_errors(tmp_path, monkeypatch, code, target):
    from openai_tools import windows_paths

    db = tmp_path / "ledger.sqlite3"
    journal = Path(str(db) + "-journal")
    journal.touch()

    def permissions(paths):
        if any(path == journal for path, _ in paths):
            path = journal if target == "sidecar" else tmp_path
            error_type = FileNotFoundError if code in (2, 3) else OSError
            raise error_type(code, "synthetic metadata failure", str(path))

    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setattr(windows_paths, "check_permissions", permissions)
    with pytest.raises(OSError):
        AccountingStore(db)
    assert not db.exists()
