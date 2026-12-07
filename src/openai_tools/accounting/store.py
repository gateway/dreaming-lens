"""Private SQLite consumption ledger using decimal strings and serialized updates."""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from .estimates import CostEstimate
from .reconciliation import read as read_reconciliation
from .reconciliation import receipt as reconciliation_receipt
from .reconciliation import save as save_reconciliation


def timestamp(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        raise ValueError("timestamp must be ISO 8601 with a timezone") from None
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(UTC)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def validate_record_times(
    started_at: str | None, finished_at: str | None
) -> tuple[str | None, str | None]:
    start = timestamp(started_at) if started_at is not None else None
    end = timestamp(finished_at) if finished_at is not None else None
    now = datetime.now(UTC)
    if (start is not None and start > now) or (end is not None and end > now):
        raise ValueError("call timestamps cannot be in the future")
    if start is not None and end is not None and end < start:
        raise ValueError("call completion cannot precede its start")
    return start.isoformat() if start else None, end.isoformat() if end else None


def _totals(records: list[dict[str, Any]]) -> dict[str, Any]:
    records = [record for record in records if record["status"] != "not_dispatched"]
    known = Decimal(0)
    unknown = 0
    for record in records:
        amount = record["estimate"]["estimated_usd"]
        if amount is None:
            unknown += 1
        else:
            known += Decimal(amount)
    return {
        "runs": len(records),
        "unknown_runs": unknown,
        "known_estimated_usd": str(known),
        "estimated_usd": None if unknown else str(known),
    }


def _records(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        json.loads(row[0]) for row in connection.execute("SELECT data FROM runs ORDER BY rowid")
    ]


class AccountingStore:
    """Stores estimates and observations in short SQLite transactions."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if not stat.S_ISREG(self.path.stat().st_mode):
                raise ValueError("accounting database must be a regular file") from None
        else:
            os.close(descriptor)
        self.path.chmod(0o600)
        with self._transaction() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ValueError("unsupported accounting database version")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS runs "
                "(run_id TEXT PRIMARY KEY, request_id TEXT, fingerprint TEXT UNIQUE, "
                "data TEXT NOT NULL)"
            )
            connection.execute("CREATE INDEX IF NOT EXISTS requests ON runs(request_id)")
            connection.execute("CREATE TABLE IF NOT EXISTS baselines (data TEXT NOT NULL)")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS reconciliations "
                "(identity TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, data TEXT NOT NULL)"
            )
            if version == 0:
                connection.execute("PRAGMA user_version=1")

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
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

    def start(self, model: str, operation: str, estimate: CostEstimate | None = None) -> str:
        run_id = str(uuid.uuid4())
        record = {
            "run_id": run_id,
            "model": model,
            "operation": operation,
            "status": "pending",
            "started_at": _now(),
            "finished_at": None,
            "request_id": None,
            "usage": None,
            "estimate": (
                estimate or CostEstimate(None, None, None, "Outcome not yet recorded.")
            ).to_dict(),
        }
        with self._transaction() as connection:
            record["observations_before"] = _observations(connection, _records(connection))
            connection.execute(
                "INSERT INTO runs(run_id, data) VALUES (?, ?)", (run_id, json.dumps(record))
            )
        return run_id

    def get(self, run_id: str) -> dict[str, Any]:
        """Inspect a reserved/finished run without changing consumption."""
        with self._transaction() as connection:
            row = connection.execute("SELECT data FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise ValueError("unknown accounting run")
        return dict(json.loads(row[0]))

    def reprice(
        self,
        run_id: str,
        calculate: Callable[[str, dict[str, Any] | None], CostEstimate],
    ) -> dict[str, Any]:
        """Explicit recalculation; retain old estimates and original receipt snapshots."""
        with self._transaction() as connection:
            row = connection.execute("SELECT data FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("unknown accounting run")
            record = json.loads(row[0])
            estimate = calculate(record["model"], record["usage"]).to_dict()
            if estimate["estimated_usd"] is None:
                raise ValueError("Cannot reprice: " + estimate["reason"])
            if record["estimate"] == estimate:
                return {**record, "repriced": False}
            replaced_at = _now()
            record.setdefault("estimate_history", []).append(
                {"estimate": record["estimate"], "replaced_at": replaced_at}
            )
            record.update(estimate=estimate, repriced_at=replaced_at)
            connection.execute(
                "UPDATE runs SET data=? WHERE run_id=?", (json.dumps(record), run_id)
            )
        return {**record, "repriced": True}

    def release_reservation(self, run_id: str) -> dict[str, Any]:
        """Caller guarantees no dispatch occurred. Retain identity, exclude consumption.

        Finished outcomes cannot be released; this operation only closes pending
        reservations and never treats missing usage from a dispatched call as zero.
        """
        with self._transaction() as connection:
            row = connection.execute("SELECT data FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("unknown accounting run")
            record = json.loads(row[0])
            if record["status"] != "pending":
                return dict(record)
            record.update(status="not_dispatched", finished_at=_now())
            return self._write_finished(connection, record)

    def finish(
        self,
        run_id: str,
        *,
        request_id: str | None,
        usage: dict[str, Any] | None,
        estimate: CostEstimate,
        status: str,
        finished_at: str | None,
    ) -> dict[str, Any]:
        with self._transaction() as connection:
            row = connection.execute("SELECT data FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("unknown accounting run")
            record = json.loads(row[0])
            _, finished = validate_record_times(record["started_at"], finished_at)
            record.update(
                request_id=request_id,
                usage=usage,
                estimate=estimate.to_dict(),
                status=status,
                finished_at=finished,
            )
            return self._write_finished(connection, record)

    def _write_finished(
        self, connection: sqlite3.Connection, record: dict[str, Any], fingerprint: str | None = None
    ) -> dict[str, Any]:
        others = [item for item in _records(connection) if item["run_id"] != record["run_id"]]
        record["before"], record["after"] = _totals(others), _totals([*others, record])
        if "observations_after" not in record:
            record["observations_after"] = _observations(connection, [*others, record])
        record.setdefault("observations_before", None)
        connection.execute(
            "INSERT INTO runs(run_id, request_id, fingerprint, data) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(run_id) DO UPDATE SET request_id=excluded.request_id, "
            "data=excluded.data",
            (record["run_id"], record["request_id"], fingerprint, json.dumps(record)),
        )
        return {**record, "recorded": True}

    def import_record(self, record: dict[str, Any], fingerprint: str) -> dict[str, Any]:
        with self._transaction() as connection:
            existing = self._find_import(connection, record, fingerprint)
            if existing is not None:
                if existing["usage"] is not None or record["usage"] is None:
                    return {**existing, "imported": False, "recorded": True}
                # Explicit import may fill a reserved/ambiguous row with received usage.
                record = {
                    **record,
                    "run_id": existing["run_id"],
                    "started_at": existing.get("started_at") or record.get("started_at"),
                    "observations_before": existing.get("observations_before"),
                }
            record = {
                **record,
                "run_id": record.get("run_id") or str(uuid.uuid4()),
                "status": "imported",
                "imported_at": _now(),
            }
            record["started_at"], record["finished_at"] = validate_record_times(
                record.get("started_at"), record.get("finished_at")
            )
            return {**self._write_finished(connection, record, fingerprint), "imported": True}

    @staticmethod
    def _find_import(
        connection: sqlite3.Connection, record: dict[str, Any], fingerprint: str
    ) -> dict[str, Any] | None:
        for existing in _records(connection):
            same_run = bool(record.get("run_id")) and record["run_id"] == existing["run_id"]
            same_request = (
                bool(record.get("request_id"))
                and record["request_id"] == existing["request_id"]
                and record["model"] == existing["model"]
                and record["operation"] == existing["operation"]
            )
            if same_run or same_request:
                return existing
        row = connection.execute(
            "SELECT data FROM runs WHERE fingerprint=?", (fingerprint,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def observe_balance(
        self, *, amount: str, observed_at: str, expires_at: str | None, scope: str
    ) -> dict[str, Any]:
        from .estimates import money

        observed = timestamp(observed_at)
        if observed > datetime.now(UTC):
            raise ValueError("balance observation cannot be in the future")
        if expires_at is not None and timestamp(expires_at) <= observed:
            raise ValueError("grant expiry must be after the observation")
        baseline = {
            "observed_usd": str(money(amount)),
            "observed_at": observed.isoformat(),
            "expires_at": timestamp(expires_at).isoformat() if expires_at else None,
            "scope": scope,
            "source": "manual billing observation",
            "recorded_at": _now(),
        }
        with self._transaction() as connection:
            connection.execute("INSERT INTO baselines(data) VALUES (?)", (json.dumps(baseline),))
        return baseline

    def status(self, *, at: str | None = None) -> dict[str, Any]:
        now = timestamp(at) if at is not None else datetime.now(UTC)
        with self._transaction() as connection:
            records = _records(connection)
            row = connection.execute(
                "SELECT data FROM baselines ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            baseline = json.loads(row[0]) if row else None
            reconciliation = read_reconciliation(connection, now)
        latest = reconciliation["latest"]
        costs = latest["costs"]["totals_by_currency"] if latest else None
        return {
            "totals": _totals(records),
            "records": records,
            "as_of": now.isoformat(),
            "balance": _balance(baseline, records, now),
            "provider_reported_spend_usd": costs.get("usd") if costs else None,
            "provider_access": "cached snapshot" if latest else "not queried",
            "reconciliation": reconciliation,
        }

    def save_reconciliation(self, snapshot: dict[str, Any]) -> None:
        """Replace a fully retrieved normalized scope/window snapshot atomically."""
        with self._transaction() as connection:
            save_reconciliation(connection, snapshot)


def _observations(connection: sqlite3.Connection, records: list[dict[str, Any]]) -> dict[str, Any]:
    now = datetime.now(UTC)
    row = connection.execute("SELECT data FROM baselines ORDER BY rowid DESC LIMIT 1").fetchone()
    return {
        "provider": reconciliation_receipt(connection, now),
        "balance": _balance(json.loads(row[0]) if row else None, records, now),
    }


def _balance(
    baseline: dict[str, Any] | None, records: list[dict[str, Any]], now: datetime
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "authoritative_current_usd": None,
        "last_observation": baseline,
        "projected_remaining_usd": None,
        "external_activity_unaccounted": True,
        "reason": "No balance observation.",
    }
    if baseline is None:
        return result
    observed = timestamp(baseline["observed_at"])
    result["observation_age_seconds"] = max(0, int((now - observed).total_seconds()))
    if observed > now:
        result["reason"] = "Observation is later than the requested projection time."
        return result
    if baseline["expires_at"] and timestamp(baseline["expires_at"]) <= now:
        result.update(projected_remaining_usd="0", reason="The observed grant has expired.")
        return result
    spent = _spend_since(records, observed, now)
    if spent is None:
        result["reason"] = "Unknown costs or timing prevent a balance projection."
        return result
    result.update(
        projected_remaining_usd=str(max(Decimal(0), Decimal(baseline["observed_usd"]) - spent)),
        reason="Local projection only; external spend and grant changes are unaccounted for.",
    )
    return result


def _spend_since(
    records: list[dict[str, Any]], observed: datetime, now: datetime
) -> Decimal | None:
    spent = Decimal(0)
    for record in records:
        if record["status"] == "not_dispatched":
            continue
        start = timestamp(record["started_at"]) if record.get("started_at") else None
        end = timestamp(record["finished_at"]) if record.get("finished_at") else None
        if end is not None and end < observed:
            continue
        if start is None or start < observed or end is None or end > now:
            return None
        amount = record["estimate"]["estimated_usd"]
        if amount is None:
            return None
        spent += Decimal(amount)
    return spent
