"""Private native request journal, atomic claims and original-byte recovery."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import stat
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from typing import Any

from .access import Owner, Refused

storage = import_module(f"{__package__}.runtime.storage")


@contextmanager
def storage_errors() -> Iterator[None]:
    """Classify only journal/storage failures, without inspecting raw error text."""
    try:
        yield
    except ValueError:
        raise Refused("unsafe_storage") from None
    except (OSError, sqlite3.Error):
        raise Refused("storage_unavailable") from None


def identifier(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise Refused("invalid_identifier")
    return value


def private_file(path: Path, *, create: bool = True) -> None:
    if create:
        try:
            fd = os.open(
                path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600
            )
        except FileExistsError:
            pass
        else:
            os.close(fd)
    try:
        info = path.lstat()
    except FileNotFoundError:
        if not create:
            return
        raise
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or (os.name != "nt" and (info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600))
    ):
        raise Refused("unsafe_storage")
    storage.check_paths([(path, True)])


def private_directory(path: Path) -> None:
    if os.name != "nt" and path.exists():
        info = path.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise Refused("unsafe_storage")
    storage.private_directory(path)


class Journal:
    def __init__(self, owner: Owner):
        self.owner = owner

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with storage_errors():
            root = self.owner.root
            if os.name != "nt" and any(path.is_symlink() for path in (root, *root.parents)):
                raise Refused("unsafe_storage")
            private_directory(root)
            path = root / "requests.sqlite3"
            private_file(path)
            for suffix in ("-journal", "-wal", "-shm"):
                sidecar = Path(str(path) + suffix)
                # Windows storage.database owns its exact vanished-leaf ACL exception.
                if os.name != "nt" and (sidecar.exists() or sidecar.is_symlink()):
                    private_file(sidecar, create=False)
            storage.database(path)
            connection = sqlite3.connect(path, timeout=10)
            connection.row_factory = sqlite3.Row
            try:
                connection.execute("PRAGMA synchronous=FULL")
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, "
                    "owner TEXT NOT NULL, "
                    "request TEXT NOT NULL, spec TEXT NOT NULL, state TEXT NOT NULL, "
                    "receipt TEXT, original BLOB, UNIQUE(owner, request))"
                )
                yield connection
                connection.commit()
            finally:
                connection.close()

    def preview(self, request: str, spec: dict[str, Any]) -> dict[str, Any]:
        encoded = json.dumps(spec, sort_keys=True)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM requests WHERE owner=? AND request=?",
                (self.owner.legacy_identity, request),
            ).fetchone():
                raise Refused("legacy_owner_unavailable")
            row = db.execute(
                "SELECT * FROM requests WHERE owner=? AND request=?", (self.owner.identity, request)
            ).fetchone()
            if row is None:
                record_id = uuid.uuid4().hex
                db.execute(
                    "INSERT INTO requests(id,owner,request,spec,state) VALUES(?,?,?,?, 'preview')",
                    (record_id, self.owner.identity, request, encoded),
                )
            else:
                if row["spec"] != encoded:
                    raise Refused("request_conflict")
                record_id = row["id"]
        return self.get(record_id)

    def get(self, record_id: str) -> dict[str, Any]:
        identifier(record_id)
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM requests WHERE id=? AND owner=?", (record_id, self.owner.identity)
            ).fetchone()
            if row is None:
                raise Refused("request_unavailable")
            return dict(row)

    def transition(self, record_id: str, before: str, after: str) -> bool:
        with self.connect() as db:
            changed = db.execute(
                "UPDATE requests SET state=? WHERE id=? AND owner=? AND state=?",
                (after, record_id, self.owner.identity, before),
            ).rowcount
        return changed == 1

    def finish(
        self, record_id: str, state: str, receipt: dict[str, Any], original: bytes | None = None
    ) -> None:
        with self.connect() as db:
            changed = db.execute(
                "UPDATE requests SET state=?,receipt=?,original=? "
                "WHERE id=? AND owner=? AND state='dispatching'",
                (state, json.dumps(receipt), original, record_id, self.owner.identity),
            ).rowcount
            if changed != 1:
                raise Refused("request_conflict")

    def original(self, record_id: str) -> bytes:
        row = self.get(record_id)
        if row["state"] != "complete" or not isinstance(row["original"], bytes):
            raise Refused("reference_unavailable")
        return row["original"]

    def deliver(self, record_id: str) -> Path:
        data = self.original(record_id)
        # Serialize file publication/recovery across processes with the journal's lock.
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._materialize(record_id, data)

    def _materialize(self, record_id: str, data: bytes) -> Path:
        directory = self.owner.root / self.owner.identity
        if directory.is_symlink():
            raise Refused("unsafe_storage")
        private_directory(directory)
        target = directory / (record_id + ".png")
        if target.exists() or target.is_symlink():
            private_file(target, create=False)
            if target.read_bytes() != data:
                raise Refused("artifact_conflict")
            return target
        temporary = directory / (uuid.uuid4().hex + ".partial")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            storage.check_paths([(temporary, True)])
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        return target

    def report(self, record_id: str, *, delivery: bool = False) -> dict[str, Any]:
        row = self.get(record_id)
        spec = json.loads(row["spec"])
        report = {
            "id": row["id"],
            "state": row["state"],
            "operation": spec["operation"],
            "reference_id": spec.get("reference_id"),
            "receipt": json.loads(row["receipt"]) if row["receipt"] else None,
            "balance": "unknown",
        }
        if row["state"] == "dispatching":
            report["state"] = "unknown_outcome"
        report["billing_notice"] = {
            "complete": (
                "Completed work remains billable. Cancelling does not automatically refund "
                "credits. The local estimate is not the final provider charge."
            ),
            "unknown_outcome": (
                "This request may have reached OpenAI and may still be billable. Cancelling "
                "does not automatically refund credits. Check provider billing; final charges "
                "are unknown."
            ),
        }.get(report["state"], "This request has not been sent to OpenAI for image generation.")
        if row["state"] == "complete":
            report["sha256"] = hashlib.sha256(row["original"]).hexdigest()
            if delivery:
                report["original_path"] = str(self.deliver(record_id))
        return report
