"""Small job interface hiding snapshots, process launch and crash recovery."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..accounting import AccountingStore
from ..credentials import resolve_key
from ..images.accounting import ImageAccounting
from ..images.requests import ImageRequest
from ..storage import check_paths, private_directory
from .processes import claim, creation_flags
from .store import TERMINAL, JobStore


def submit(
    request: ImageRequest, *, jobs_dir: Path, output_dir: Path, accounting_db: Path
) -> dict[str, Any]:
    check_paths([(jobs_dir, True), (output_dir, False), (accounting_db, True)])
    key = resolve_key()
    if request.session and request.session.parent_job_id and not accounting_db.is_file():
        raise ValueError("Original session ledger unavailable; restore it before continuing.")
    store = JobStore(jobs_dir)
    job_id = str(uuid.uuid4())
    directory = store.directory(job_id)
    private_directory(directory)
    fingerprint = request.snapshot(directory)
    output_dir.mkdir(parents=True, exist_ok=True)
    destination = (output_dir / job_id).resolve()
    private_directory(destination)
    ledger = AccountingStore(accounting_db)
    accounting = ImageAccounting(
        request.options.model, "session" if request.session else request.operation, ledger
    )
    now = time.time()
    record = {
        "job_id": job_id,
        "run_id": accounting.run_id,
        "state": "queued",
        "created_at": now,
        "updated_at": now,
        "dispatched": False,
        "cancel_requested": False,
        "output_dir": str(destination),
        "accounting_db": str(accounting_db.resolve()),
        "fingerprint": fingerprint,
    }
    if request.session is not None:
        record["session"] = asdict(request.session)
        record["effective_tool"] = request.session.tool(
            request.options, references=bool(request.images)
        )
    try:
        store.create(record)
    except (ValueError, OSError, sqlite3.Error):
        ledger.release_reservation(accounting.run_id)
        raise
    try:
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "openai_tools.cli",
                "jobs",
                "worker",
                job_id,
                "--jobs-dir",
                str(store.root),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=sys.platform != "win32",
            creationflags=creation_flags(),
            env=None if "OPENAI_API_KEY" in os.environ else {**os.environ, "OPENAI_API_KEY": key},
        )
    except OSError:
        store.update(job_id, state="failed", message="Local worker launch failed; not dispatched.")
    return status(job_id, jobs_dir=jobs_dir)


def status(job_id: str, *, jobs_dir: Path) -> dict[str, Any]:
    store = JobStore(jobs_dir)
    record = store.read(job_id)
    check_paths([(Path(record["output_dir"]), False)])
    if record["state"] in ("running", "saving"):
        record = _recover(store, job_id, store.claim_path(job_id))
    _accounting_evidence(record)
    try:
        record["retained_files"] = sorted(
            str(path) for path in Path(record["output_dir"]).iterdir() if path.is_file()
        )
    except OSError:
        record["retained_files"] = []
        record["artifact_inspection_error"] = (
            "Output directory unavailable; inspect its saved path."
        )
    return _public(record)


def _recover(store: JobStore, job_id: str, lock_path: Path) -> dict[str, Any]:
    with claim(lock_path) as acquired:
        record = store.read(job_id)
        if acquired and record["state"] in ("running", "saving"):
            record = store.update(
                job_id,
                state="unknown_outcome"
                if record["dispatched"] and record["state"] != "saving"
                else "interrupted",
                message="Worker stopped. Inspect retained evidence; no request was replayed. "
                "Remote work and charges may continue.",
            )
        return record


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value for key, value in record.items() if key not in ("fingerprint", "accounting_db")
    } | {
        "elapsed_seconds": max(
            0,
            (
                record.get("execution_finished_at", record["updated_at"])
                if record["state"] in TERMINAL
                else record["updated_at"]
                if "sequence" in record
                else time.time()
            )
            - record["created_at"],
        )
    }


def cancel(job_id: str, *, jobs_dir: Path) -> dict[str, Any]:
    store = JobStore(jobs_dir)
    # Serialize against claim/start and recovery while deciding queued cancellation.
    with store.claim(job_id) as acquired:
        store.request_cancel(job_id, unclaimed=acquired)
    return status(job_id, jobs_dir=jobs_dir)


def watch(
    job_id: str, *, jobs_dir: Path, after: int = 0, interval: float = 0.25
) -> Iterator[dict[str, Any]]:
    if after < 0 or interval <= 0:
        raise ValueError("after must be nonnegative and interval positive")
    store = JobStore(jobs_dir)
    # Validate once inside the private state tree; polling uses SQLite and OS locks only.
    lock_path = store.claim_path(job_id)
    while True:
        current = store.read(job_id)
        if current["state"] in ("running", "saving"):
            current = _recover(store, job_id, lock_path)
        for event in store.events(job_id, after):
            after = event["sequence"]
            yield _public(event)
        if current["state"] in TERMINAL:
            _accounting_evidence(current)
            return
        time.sleep(interval)


def release_undispatched(record: dict[str, Any]) -> None:
    if record["state"] in TERMINAL and not record["dispatched"]:
        _ledger(record).release_reservation(record["run_id"])


def _ledger(record: dict[str, Any]) -> AccountingStore:
    path = Path(record["accounting_db"])
    if not path.is_file():
        raise OSError("reserved ledger unavailable")
    return AccountingStore(path)


def _accounting_evidence(record: dict[str, Any]) -> None:
    try:
        release_undispatched(record)
        if record.get("accounting") is None:
            record["accounting"] = _ledger(record).get(record["run_id"])
    except (OSError, sqlite3.Error, ValueError):
        record.setdefault("accounting", None)
        record["accounting_inspection_error"] = (
            "Ledger unavailable; retain job and artifact evidence."
        )
