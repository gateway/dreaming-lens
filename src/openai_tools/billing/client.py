"""Read-only administrative API adapter. No generation credentials or credit endpoint."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openai import APIError, DefaultHttpxClient, OpenAI, omit

from ..accounting import AccountingStore
from ..accounting.store import timestamp
from .records import cost_totals, normalize_page


class ProviderUsageClient:
    """Owns its SDK/HTTP transport. Sync is explicit; missing admin access is optional."""

    def __init__(self, admin_key: str | None = None, *, http_client: Any = None) -> None:
        key = admin_key if admin_key is not None else os.environ.get("OPENAI_ADMIN_KEY", "")
        self._client = (
            OpenAI(
                api_key="",
                admin_api_key=key.strip(),
                organization="",
                project="",
                base_url="https://api.openai.com/v1",
                max_retries=0,
                timeout=30,
                http_client=http_client or DefaultHttpxClient(follow_redirects=False),
            )
            if key.strip()
            else None
        )

    def __enter__(self) -> ProviderUsageClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def sync(
        self,
        database: str | Path,
        *,
        organization_id: str,
        project_ids: list[str],
        start_time: str,
        end_time: str,
    ) -> dict[str, Any]:
        start, end = timestamp(start_time), timestamp(end_time)
        if start >= end or end > datetime.now(UTC) or start.timestamp() < 0:
            raise ValueError("sync requires a past, increasing time window")
        if start.microsecond or end.microsecond:
            raise ValueError("sync timestamps must use whole seconds")
        if not organization_id.strip() or any(not item.strip() for item in project_ids):
            raise ValueError("organization and project IDs must be nonempty")
        if self._client is None:
            return {
                "provider_access": "unavailable",
                "reason": "Optional OPENAI_ADMIN_KEY is not configured; "
                "local estimates remain usable.",
            }
        projects = sorted(set(project_ids))
        snapshot = {
            "scope": {
                "provider": "openai",
                "organization_id": organization_id,
                "project_ids": projects,
            },
            "window": {
                "start_time": int(start.timestamp()),
                "end_time": int(end.timestamp()),
                "bucket_width": "1d",
            },
            "fetch_started_at": datetime.now(UTC).isoformat(),
            "completeness": "paginated response; provider reporting may lag or change",
            "single_job_attribution": False,
        }
        try:
            client = self._client.with_options(organization=organization_id)
            costs = _pages(client, "costs", snapshot["window"], projects)
            usage = _pages(client, "images", snapshot["window"], projects)
        except (APIError, ValueError, KeyError, TypeError, AttributeError):
            return {
                "provider_access": "unavailable",
                "reason": "Administrative sync failed; previous snapshots retained. "
                "Check admin access, network and requested scope. No generation request was made.",
            }
        snapshot.update(
            fetched_at=datetime.now(UTC).isoformat(),
            costs={
                **costs,
                "totals_by_currency": cost_totals(costs["buckets"]),
                "coverage": "all cost line items in requested scope",
            },
            image_usage=usage,
        )
        store = AccountingStore(database)
        store.save_reconciliation(snapshot)
        return {"provider_access": "available", "snapshot": snapshot}


def _pages(
    client: OpenAI,
    kind: str,
    window: Any,
    projects: list[str],
) -> dict[str, Any]:
    method = getattr(client.admin.organization.usage.with_raw_response, kind)
    page = None
    cursors: set[str] = set()
    buckets: list[dict[str, Any]] = []
    while True:
        raw = method(
            **window,
            project_ids=projects,
            page=page or omit,
            group_by=["project_id", "line_item"]
            if kind == "costs"
            else ["project_id", "model", "source", "size"],
        )
        try:
            data = json.loads(raw.http_response.text, parse_float=Decimal)
        finally:
            raw.http_response.close()
        for bucket in normalize_page(data, kind, projects):
            if buckets and bucket["start_time"] < buckets[-1]["end_time"]:
                raise ValueError("overlapping provider buckets")
            buckets.append(bucket)
        if not data["has_more"]:
            break
        page = data.get("next_page")
        if not isinstance(page, str) or not page or page in cursors:
            raise ValueError("invalid provider pagination")
        cursors.add(page)
    return {"buckets": buckets}
