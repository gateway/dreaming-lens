"""One local process per job; locks and durable dispatch markers forbid replay."""

from __future__ import annotations

import os
import signal
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from types import FrameType
from typing import Any

from ..accounting import AccountingStore
from ..images import ImageClient, ImageError
from ..images.artifacts import PreviewWriter, save_artifacts
from ..images.requests import ImageRequest
from ..images.streaming import ImagePreview
from ..storage import check_paths
from .service import release_undispatched
from .store import TERMINAL, JobStore


class _Cancelled(BaseException):
    pass


def _interrupt(signum: int, frame: FrameType | None) -> None:
    raise _Cancelled()


@contextmanager
def _cancellation(store: JobStore, job_id: str) -> Iterator[None]:
    """The monitor signals only its own process; no persisted PID can be reused."""
    stopped = threading.Event()
    previous = signal.signal(signal.SIGTERM, _interrupt) if os.name != "nt" else None

    def monitor() -> None:
        while not stopped.wait(0.1):
            try:
                cancelled = store.read(job_id)["cancel_requested"]
            except (OSError, sqlite3.Error):
                continue
            if cancelled:
                if os.name == "nt":
                    # Windows SIGTERM bypasses Python handlers. The committed cancel flag
                    # and released claim let status recover conservatively, without replay.
                    os._exit(0)
                os.kill(os.getpid(), signal.SIGTERM)
                return

    watcher = threading.Thread(target=monitor, daemon=True)
    watcher.start()
    try:
        yield
    finally:
        stopped.set()
        watcher.join()
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)


def run_worker(job_id: str, *, jobs_dir: Path, client_factory: Any = ImageClient) -> int:
    """Run in a process main thread. Never restart a claimed/dispatched job."""
    store = JobStore(jobs_dir)
    with store.claim(job_id) as acquired:
        if not acquired:
            return 0
        record = store.read(job_id)
        if record["state"] != "queued":
            return 0
        store.update(job_id, state="running")
        try:
            with _cancellation(store, job_id):
                _execute(store, record, client_factory)
        except _Cancelled:
            latest = store.read(job_id)
            if latest["state"] in TERMINAL:
                return 0
            stopped = store.update(
                job_id,
                state="unknown_outcome"
                if latest["dispatched"] and latest["state"] != "saving"
                else "interrupted",
                cancel_requested=True,
                message="Local worker stopped; remote work and charges may continue.",
            )
            release_undispatched(stopped)
        except (ImageError, ValueError, OSError, sqlite3.Error) as exc:
            _failure(store, job_id, exc)
    return 0


def _execute(store: JobStore, record: dict[str, Any], client_factory: Any) -> None:
    job_id = record["job_id"]
    check_paths([(Path(record["output_dir"]), True), (Path(record["accounting_db"]), True)])
    request = ImageRequest.load(store.directory(job_id), record["fingerprint"])
    if request.session is not None and not Path(record["accounting_db"]).is_file():
        raise ValueError("Original session ledger unavailable; restore it before continuing.")
    previews = PreviewWriter(Path(record["output_dir"]))

    def on_preview(preview: ImagePreview) -> None:
        previews(preview)
        store.update(
            job_id,
            previews=previews.entries,
            request_id=preview.request_id,
            message="Incomplete preview received; final image still pending.",
        )

    callback = on_preview if request.options.partial_images is not None else None
    with client_factory(
        timeout=request.timeout,
        accounting_store=AccountingStore(record["accounting_db"]),
        accounting_run_id=record["run_id"],
    ) as client:
        if store.read(job_id)["cancel_requested"]:
            raise _Cancelled()
        # Durable marker before entering the SDK: a crash now is ambiguous, never replayable.
        store.update(job_id, dispatched=True)
        if request.session is not None:
            result = client.session_turn(request, evidence_dir=store.directory(job_id))
        elif request.operation == "generate":
            result = client.generate(request.prompt, options=request.options, on_preview=callback)
        else:
            result = client.edit(
                request.prompt,
                images=request.images,
                mask=request.mask,
                markup=request.markup,
                options=request.options,
                on_preview=callback,
            )
    # Preserve paid output independently when the state filesystem is unavailable.
    with suppress(OSError, sqlite3.Error):
        store.update(
            job_id,
            state="saving",
            message="Final image received; saving artifacts.",
            request_id=result.request_id,
            usage=result.usage,
            accounting=result.accounting,
            received_images=len(result.images),
        )
    receipt = save_artifacts(
        result,
        operation=request.operation,
        options=request.options,
        destination=Path(record["output_dir"]),
        edit=request.edit_metadata(store.directory(job_id)),
        previews=previews.entries,
    )
    store.update(job_id, state="completed", receipt=receipt.to_dict(), message="Final image saved.")
    if request.session is not None:
        from ..images.sessions import reconcile

        reconcile(store, request.session.session_id)


def _failure(store: JobStore, job_id: str, exc: Exception) -> None:
    record = store.read(job_id)
    details: dict[str, Any] = {}
    if isinstance(exc, ImageError):
        details = {
            "request_id": exc.request_id,
            "usage": exc.usage,
            "accounting": exc.accounting,
            "http_status": exc.status,
        }
    ambiguous = record["dispatched"] and record["state"] != "saving"
    if isinstance(exc, ImageError) and (exc.status is not None or exc.usage is not None):
        ambiguous = False
    # Never include arbitrary OS/SDK exception strings, paths or response bodies.
    failed = store.update(
        job_id,
        state="unknown_outcome" if ambiguous else "failed",
        message=str(exc)
        if isinstance(exc, ImageError)
        else "Worker failed. Inspect retained files and accounting before retrying.",
        **details,
    )
    release_undispatched(failed)
