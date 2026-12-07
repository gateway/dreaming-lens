"""Private local job state, ordered events and process-lifetime claims (POSIX)."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..configuration import require_posix

if sys.platform != "win32":
    import fcntl

TERMINAL = {"completed", "failed", "interrupted", "unknown_outcome"}


class JobStore:
    def __init__(self, root: str | Path) -> None:
        require_posix()
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root.chmod(0o700)
        self.path = self.root / "jobs.sqlite3"
        descriptor = os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(descriptor)
        self.path.chmod(0o600)
        with self.transaction() as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, data TEXT)")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS events "
                "(seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, data TEXT)"
            )

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def directory(self, job_id: str) -> Path:
        if str(uuid.UUID(job_id)) != job_id:
            raise ValueError("invalid job ID")
        return self.root / job_id

    @contextmanager
    def claim(self, job_id: str) -> Iterator[bool]:
        # A process death releases flock; no heartbeat guesses or PID reuse races.
        with (self.directory(job_id) / "claim.lock").open("a+b") as lock:
            os.chmod(lock.name, 0o600)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            try:
                yield True
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def create(self, record: dict[str, Any]) -> None:
        with self.transaction() as connection:
            if record.get("session") is not None:
                from ..images.sessions import reserve_turn

                reserve_turn(connection, record)
            connection.execute(
                "INSERT INTO jobs VALUES (?, ?)", (record["job_id"], json.dumps(record))
            )
            self._event(connection, record)

    def read(self, job_id: str) -> dict[str, Any]:
        self.directory(job_id)
        with self.transaction() as connection:
            return self._read(connection, job_id)

    @staticmethod
    def _read(connection: sqlite3.Connection, job_id: str) -> dict[str, Any]:
        row = connection.execute("SELECT data FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise ValueError("unknown job ID")
        return dict(json.loads(row[0]))

    def update(self, job_id: str, **changes: Any) -> dict[str, Any]:
        with self.transaction() as connection:
            record = self._read(connection, job_id)
            now = time.time()
            if changes.get("state", record["state"]) in TERMINAL:
                record.setdefault(
                    "execution_finished_at",
                    record["updated_at"] if record["state"] in TERMINAL else now,
                )
            record.update(changes, updated_at=now)
            connection.execute("UPDATE jobs SET data=? WHERE id=?", (json.dumps(record), job_id))
            self._event(connection, record)
            return record

    def request_cancel(self, job_id: str, *, unclaimed: bool) -> None:
        with self.transaction() as connection:
            record = self._read(connection, job_id)
            if record["state"] in TERMINAL:
                return
            if unclaimed and not record["dispatched"]:
                record["state"] = "interrupted"
            if record["state"] in TERMINAL:
                record.setdefault("execution_finished_at", time.time())
            record.update(
                cancel_requested=True,
                updated_at=time.time(),
                message="Local cancellation requested; remote work/charges may continue.",
            )
            connection.execute("UPDATE jobs SET data=? WHERE id=?", (json.dumps(record), job_id))
            self._event(connection, record)

    @staticmethod
    def _event(connection: sqlite3.Connection, record: dict[str, Any]) -> None:
        connection.execute(
            "INSERT INTO events(job_id, data) VALUES (?, ?)", (record["job_id"], json.dumps(record))
        )

    def events(self, job_id: str, after: int) -> list[dict[str, Any]]:
        with self.transaction() as connection:
            return [
                {**json.loads(data), "sequence": seq}
                for seq, data in connection.execute(
                    "SELECT seq, data FROM events WHERE job_id=? AND seq>? ORDER BY seq",
                    (job_id, after),
                )
            ]
