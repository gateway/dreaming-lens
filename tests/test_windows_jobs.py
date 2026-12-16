"""Windows command enablement and process/storage policy without provider access."""

import json
import subprocess
from pathlib import Path

import pytest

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
