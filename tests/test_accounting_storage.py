"""Executable accounting commands preserve existing ledger bytes when reading."""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def accounting_cli(tmp_path):
    python = os.environ.get("OPENAI_TOOLS_TEST_PYTHON", sys.executable)
    executable = Path(python).parent / "openai-tools"
    environment = os.environ.copy()
    environment.pop("OPENAI_API_KEY", None)
    environment.pop("PYTHONPATH", None)
    environment["OPENAI_TOOLS_HOME"] = str(tmp_path / "private-state")

    def call(action, database, *arguments, code=0):
        result = subprocess.run(
            [str(executable), "accounting", action, "--accounting-db", str(database), *arguments],
            cwd=tmp_path,
            env=environment,
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert result.returncode == code, result.stderr
        return json.loads(result.stdout if code == 0 else result.stderr)

    return call


def ledger_snapshot(database):
    content = database.read_bytes()
    with sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True) as connection:
        logical = {
            "user_version": connection.execute("PRAGMA user_version").fetchone()[0],
            "dump": list(connection.iterdump()),
            "integrity": connection.execute("PRAGMA integrity_check").fetchone()[0],
        }
    header = {
        "change_counter": int.from_bytes(content[24:28], "big"),
        "version_valid_for": int.from_bytes(content[92:96], "big"),
    }
    return content, logical, header


@pytest.mark.parametrize("populated", [False, True])
def test_repeated_status_preserves_current_schema_bytes(tmp_path, accounting_cli, populated):
    database = tmp_path / "ledger.sqlite3"
    if populated:
        accounting_cli(
            "baseline", database, "--amount", "12.34", "--observed-at", "2026-01-01T00:00:00Z"
        )
    else:
        accounting_cli("status", database)
    before, logical, header = ledger_snapshot(database)
    previous = None
    for _ in range(3):
        status = accounting_cli("status", database, "--at", "2026-12-01T00:00:00Z")
        assert status["as_of"] == "2026-12-01T00:00:00+00:00"
        assert status["provider_access"] == "not queried"
        if previous is not None:
            assert status == previous
        previous = status
        after, current_logical, current_header = ledger_snapshot(database)
        assert current_logical == logical
        assert current_logical["integrity"] == "ok"
        assert current_logical["user_version"] == 1
        assert current_header == header
        assert after == before


@pytest.mark.parametrize("version", [0, 1])
def test_status_completes_existing_schema_and_preserves_rows(tmp_path, accounting_cli, version):
    database = tmp_path / "ledger.sqlite3"
    baseline = accounting_cli(
        "baseline", database, "--amount", "12.34", "--observed-at", "2026-01-01T00:00:00Z"
    )
    with sqlite3.connect(database) as connection:
        connection.execute("DROP TABLE reconciliations")
        connection.execute(f"PRAGMA user_version={version}")
    status = accounting_cli("status", database)
    assert status["balance"]["last_observation"] == baseline
    before, logical, _ = ledger_snapshot(database)
    assert logical["user_version"] == 1
    assert any("CREATE TABLE reconciliations" in line for line in logical["dump"])
    accounting_cli("status", database)
    assert database.read_bytes() == before


@pytest.mark.parametrize("kind", ["future-version", "corrupt", "directory"])
def test_status_rejects_invalid_database_without_changing_it(tmp_path, accounting_cli, kind):
    database = tmp_path / "invalid.sqlite3"
    if kind == "directory":
        database.mkdir()
        before = None
    else:
        if kind == "future-version":
            with sqlite3.connect(database) as connection:
                connection.execute("PRAGMA user_version=2")
        else:
            database.write_bytes(b"invalid SQLite fixture")
        before = database.read_bytes()
    result = accounting_cli("status", database, code=1)
    assert result["status"] == "error"
    if kind == "future-version":
        assert result["message"] == "unsupported accounting database version"
    elif kind == "directory":
        assert result["message"] == "accounting database must be a regular file"
        assert list(database.iterdir()) == []
    else:
        assert result["message"] == (
            "Could not read inputs or update local files. Check paths and permissions."
        )
    if before is not None:
        assert database.read_bytes() == before
