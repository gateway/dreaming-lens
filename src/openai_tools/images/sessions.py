"""Session heads and history over existing private jobs, with atomic turn reservation."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..jobs.store import TERMINAL, JobStore
from ..storage import check_paths
from .conversation_pricing import session_costs


def reserve_turn(connection: sqlite3.Connection, record: dict[str, Any]) -> None:
    context = record["session"]
    connection.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, data TEXT)")
    row = connection.execute(
        "SELECT data FROM sessions WHERE id=?", (context["session_id"],)
    ).fetchone()
    if row is None:
        if context["parent_job_id"] is not None:
            raise ValueError("unknown session ID")
        session = {
            "session_id": context["session_id"],
            "head": None,
            "created_job_id": record["job_id"],
            "pending": None,
        }
    else:
        session = json.loads(row[0])
        if session["pending"] is not None or session["head"] != context["parent_job_id"]:
            raise ValueError(
                "Session head conflict or pending turn. Inspect sessions resume/history; "
                "no request was dispatched."
            )
        if session["head"] is not None:
            _validate_continuation(connection, record, session["head"])
    session["pending"] = record["job_id"]
    connection.execute(
        "INSERT INTO sessions VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
        (context["session_id"], json.dumps(session)),
    )


def _validate_continuation(
    connection: sqlite3.Connection, record: dict[str, Any], head: str
) -> None:
    parent = JobStore._read(connection, head)
    saved = parent["receipt"]["session"]
    context = record["session"]
    if (
        context["previous_response_id"] != saved["response_id"]
        or context["previous_image_id"] != saved["image_id"]
        or context["model"] != saved["model"]
        or record["accounting_db"] != parent["accounting_db"]
        or {k: v for k, v in record["effective_tool"].items() if k != "action"}
        != {k: v for k, v in saved["effective_tool"].items() if k != "action"}
    ):
        raise ValueError("Session context, models, options or ledger differ from its saved head")


def _read(connection: sqlite3.Connection, session_id: str) -> dict[str, Any]:
    try:
        row = connection.execute("SELECT data FROM sessions WHERE id=?", (session_id,)).fetchone()
    except sqlite3.OperationalError:
        raise ValueError("unknown session ID or unavailable session database") from None
    if row is None:
        raise ValueError("unknown session ID")
    return dict(json.loads(row[0]))


def release(session_id: str, job_id: str, *, jobs_dir: Path) -> dict[str, Any]:
    """Explicitly clear only an undispatched or definitively rejected pending turn."""
    store = JobStore(jobs_dir)
    with store.claim(job_id) as acquired:
        if not acquired:
            raise ValueError("Turn still running; it cannot be released.")
        with store.transaction() as connection:
            session = _read(connection, session_id)
            job = store._read(connection, job_id)
            rejected = job["state"] == "failed" and job.get("http_status") in (
                400,
                401,
                403,
                404,
                422,
                429,
            )
            if (
                session["pending"] != job_id
                or job["state"] not in TERMINAL
                or (job["dispatched"] and not rejected)
            ):
                raise ValueError(
                    "Only the pending undispatched/rejected turn can be released; "
                    "unknown outcomes must retain their evidence."
                )
            session["pending"] = None
            connection.execute(
                "UPDATE sessions SET data=? WHERE id=?", (json.dumps(session), session_id)
            )
    return show(session_id, jobs_dir=jobs_dir)


def reconcile(store: JobStore, session_id: str) -> dict[str, Any]:
    """Advance only from a completed receipt; callable keylessly after a state write failure."""
    with store.transaction() as connection:
        session = _read(connection, session_id)
        if session["pending"] is not None:
            job = store._read(connection, session["pending"])
            receipt = job.get("receipt")
            if receipt is not None and job["state"] == "completed":
                _validate_receipt(job, receipt)
                session.update(head=job["job_id"], pending=None)
                connection.execute(
                    "UPDATE sessions SET data=? WHERE id=?", (json.dumps(session), session_id)
                )
        return session


def _validate_receipt(job: dict[str, Any], receipt: dict[str, Any]) -> None:
    check_paths([(Path(receipt["manifest"]), False)])
    manifest = json.loads(Path(receipt["manifest"]).read_text())
    check_paths([(Path(path), False) for path in manifest.get("images", [])])
    if (
        manifest.get("status") != "complete"
        or manifest.get("session", {}).get("session_id") != job["session"]["session_id"]
        or manifest.get("accounting", {}).get("run_id") != job["run_id"]
        or not manifest.get("images")
        or any(not Path(path).is_file() for path in manifest["images"])
    ):
        raise ValueError("Session receipt incomplete; inspect retained files without resubmission")
    hashes = manifest.get("image_sha256")
    if hashes is not None and hashes != [
        hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in manifest["images"]
    ]:
        raise ValueError("Saved session image bytes changed; inspect originals before continuing")


def show(session_id: str, *, jobs_dir: Path) -> dict[str, Any]:
    from ..jobs.service import status

    store = JobStore(jobs_dir)
    session = reconcile(store, session_id)
    with store.transaction() as connection:
        jobs = [
            json.loads(row[0])
            for row in connection.execute(
                "SELECT data FROM jobs WHERE json_extract(data, '$.session.session_id')=? "
                "ORDER BY rowid",
                (session_id,),
            )
        ]
    turns = [status(job["job_id"], jobs_dir=jobs_dir) for job in jobs]
    for turn in turns:
        accounting = turn.get("accounting") or {}
        if turn["state"] in TERMINAL and not turn["dispatched"]:
            turn["costs"] = {
                "estimated_usd": "0",
                "known_estimated_usd": "0",
                "unknown_components": 0,
                "reason": "Durable marker confirms no provider request was dispatched.",
            }
        elif isinstance(turn.get("usage"), dict):
            turn["costs"] = session_costs(accounting.get("model", ""), turn["usage"])
    first = jobs[0]
    tool = first.get("effective_tool") or first.get("receipt", {}).get("session", {}).get(
        "effective_tool", {}
    )
    return {
        **session,
        "jobs_dir": str(store.root),
        "turns": turns,
        "costs": _subtotal(turns),
        "models": {"conversation": first["session"]["model"], "image": tool.get("model")},
    }


def _subtotal(turns: list[dict[str, Any]]) -> dict[str, Any]:
    known = Decimal(0)
    unknown = 0
    for turn in turns:
        costs = turn.get("costs", {})
        known += Decimal(costs.get("known_estimated_usd", "0"))
        unknown += costs.get("unknown_components", 2)
    return {
        "known_estimated_usd": str(known),
        "unknown_components": unknown,
        "estimated_usd": str(known) if not unknown else None,
        "reason": "Local estimates include retained-context input; not invoices or credit.",
    }
