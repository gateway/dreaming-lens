"""Image usage adapter for the reusable local ledger."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

from ..accounting.estimates import CostEstimate
from .pricing import estimate_image_usage


class ImageAccountingStore(Protocol):
    """The existing ledger contract used by synchronous image requests."""

    def start(self, model: str, operation: str, estimate: CostEstimate | None = None) -> str: ...

    def get(self, run_id: str) -> dict[str, Any]: ...

    def finish(
        self,
        run_id: str,
        *,
        request_id: str | None,
        usage: dict[str, Any] | None,
        estimate: CostEstimate,
        status: str,
        finished_at: str | None,
    ) -> dict[str, Any]: ...


class ImageAccounting:
    def __init__(
        self,
        model: str,
        operation: str,
        store: ImageAccountingStore | None,
        run_id: str | None = None,
    ) -> None:
        self.model, self.operation, self.store = model, operation, store
        self.started_at = datetime.now(UTC).isoformat()
        if run_id is not None:
            if store is None:
                raise ValueError("a reserved accounting run requires a store")
            record = store.get(run_id)
            if (record["model"], record["operation"], record["status"]) != (
                model,
                operation,
                "pending",
            ):
                raise ValueError("accounting reservation does not match a pending request")
            self.run_id = run_id
            self.started_at = record["started_at"]
            return
        self.run_id = (
            store.start(model, operation, estimate_image_usage(model, None))
            if store
            else str(uuid.uuid4())
        )

    def finish(
        self, *, request_id: str | None, usage: dict[str, Any] | None, status: str
    ) -> dict[str, Any]:
        estimate = estimate_image_usage(self.model, usage)
        finished_at = datetime.now(UTC).isoformat() if status != "unknown_outcome" else None
        record = {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "finished_at": finished_at,
            "model": self.model,
            "operation": self.operation,
            "request_id": request_id,
            "usage": usage,
            "status": status,
            "estimate": estimate.to_dict(),
            "recorded": False,
            "before": None,
            "after": None,
        }
        if self.store is None:
            return record
        try:
            return self.store.finish(
                self.run_id,
                request_id=request_id,
                usage=usage,
                estimate=estimate,
                status=status,
                finished_at=finished_at,
            )
        except (sqlite3.Error, OSError, ValueError):
            return {
                **record,
                "persistence_error": "Usage received but ledger update failed; "
                "retain this record before retrying.",
            }
