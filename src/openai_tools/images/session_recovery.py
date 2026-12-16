"""Explicit local session recovery from saved provider evidence; never network or replay."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..accounting import AccountingStore
from ..jobs.store import TERMINAL, JobStore
from ..storage import check_paths
from .client import ImageError
from .conversation import _result, usage_envelope
from .pricing import estimate_image_usage
from .requests import ImageRequest
from .sessions import _validate_receipt, show


def resume(session_id: str, *, jobs_dir: Path) -> dict[str, Any]:
    session = show(session_id, jobs_dir=jobs_dir)
    store = JobStore(jobs_dir)
    warnings = []
    for turn in session["turns"]:
        try:
            with store.claim(turn["job_id"]) as acquired:
                if acquired:
                    _recover(store, store.read(turn["job_id"]))
        except (OSError, sqlite3.Error, ValueError, ImageError):
            warnings.append(
                {
                    "job_id": turn["job_id"],
                    "message": "Local evidence incomplete or inconsistent; inspect this "
                    "turn's retained files and ledger. No request was sent.",
                }
            )
    return {
        **show(session_id, jobs_dir=jobs_dir),
        "recovery_warnings": warnings,
        "recovery_status": "partial" if warnings else "inspected",
    }


def _recover(store: JobStore, job: dict[str, Any]) -> None:
    manifest_path = Path(job["output_dir"]) / "manifest.json"
    response_path = store.directory(job["job_id"]) / "response.json"
    check_paths([(manifest_path, False), (response_path, True)])
    if job["state"] not in TERMINAL or not manifest_path.is_file():
        return
    receipt = {**json.loads(manifest_path.read_text()), "manifest": str(manifest_path)}
    _validate_receipt(job, receipt)
    if not response_path.is_file():
        raise ValueError("Private response evidence unavailable; cannot recover a session turn")
    saved = json.loads(response_path.read_text())
    request = ImageRequest.load(store.directory(job["job_id"]), job["fingerprint"])
    assert request.session is not None
    usage = usage_envelope(saved["body"], request.session.model)
    result = _result(saved["body"], request, saved["request_id"], usage)
    if (
        result.session is None
        or result.session["response_id"] != receipt["session"]["response_id"]
        or [Path(p).read_bytes() for p in receipt["images"]] != list(result.images)
    ):
        raise ValueError("Saved session artifacts differ from provider evidence; recovery refused")
    accounting = _repair_accounting(job, usage, saved["request_id"])
    # Preserve the original manifest/receipt snapshots; publish repaired usage separately.
    changes = {"state": "completed", "receipt": receipt, "usage": usage, "accounting": accounting}
    if any(job.get(key) != value for key, value in changes.items()):
        store.update(
            job["job_id"],
            **changes,
            message="Recovered from local response and original artifacts; no request dispatched.",
        )


def _repair_accounting(
    job: dict[str, Any], usage: dict[str, Any], request_id: str | None
) -> dict[str, Any]:
    path = Path(job["accounting_db"])
    if not path.is_file():
        raise ValueError("Original session ledger unavailable; restore it before local recovery")
    store = AccountingStore(path)
    record = store.get(job["run_id"])
    if record.get("request_id") not in (None, request_id):
        raise ValueError("Ledger request identity disagrees with retained response")
    if record["usage"] == usage and record["status"] == "complete":
        existing = job.get("accounting") or {}
        return (
            existing if {k: v for k, v in existing.items() if k != "recorded"} == record else record
        )
    return store.finish(
        job["run_id"],
        request_id=request_id,
        usage=usage,
        estimate=estimate_image_usage(record["model"], usage),
        status="complete",
        finished_at=record.get("finished_at") or datetime.now(UTC).isoformat(),
    )
