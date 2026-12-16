"""Domain-independent snapshot persistence; overlapping queries are never summed."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any


def save(connection: sqlite3.Connection, snapshot: dict[str, Any]) -> None:
    identity = json.dumps([snapshot["scope"], snapshot["window"]], sort_keys=True)
    connection.execute(
        "INSERT INTO reconciliations(identity, fetched_at, data) VALUES (?, ?, ?) "
        "ON CONFLICT(identity) DO UPDATE SET fetched_at=excluded.fetched_at, data=excluded.data",
        (identity, snapshot["fetched_at"], json.dumps(snapshot)),
    )


def read(connection: sqlite3.Connection, now: datetime) -> dict[str, Any]:
    snapshots = []
    for row in connection.execute("SELECT data FROM reconciliations ORDER BY fetched_at, rowid"):
        snapshot = json.loads(row[0])
        age = (now - datetime.fromisoformat(snapshot["fetched_at"])).total_seconds()
        snapshot["age_seconds"] = max(0, int(age))
        snapshot["fetched_after_as_of"] = age < 0
        snapshots.append(snapshot)
    return {"snapshots": snapshots, "latest": snapshots[-1] if snapshots else None}


def receipt(connection: sqlite3.Connection, now: datetime) -> dict[str, Any] | None:
    latest = read(connection, now)["latest"]
    if latest is None:
        return None
    return {
        **{key: value for key, value in latest.items() if key not in ("costs", "image_usage")},
        "totals_by_currency": latest["costs"]["totals_by_currency"],
        "cost_coverage": latest["costs"]["coverage"],
    }
