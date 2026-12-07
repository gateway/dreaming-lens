"""Import captured observations as receipt evidence, never as current ledger state."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


def _fields(data: Any, names: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("receipt observation must be an object")
    result = {key: data[key] for key in names.split() if key in data}
    if any(value is not None and type(value) not in (str, int, bool) for value in result.values()):
        raise ValueError("receipt observation fields must be scalar values")
    return result


def _provider(data: Any) -> dict[str, Any] | None:
    if data is None:
        return None
    result = _fields(
        data,
        "fetch_started_at fetched_at completeness single_job_attribution "
        "age_seconds fetched_after_as_of cost_coverage",
    )
    if result.get("single_job_attribution") is not False:
        raise ValueError("aggregate observations cannot establish single-job attribution")
    scope = _fields(data.get("scope"), "provider organization_id")
    projects = data["scope"].get("project_ids", [])
    if not isinstance(projects, list) or any(not isinstance(item, str) for item in projects):
        raise ValueError("observation project IDs must be strings")
    scope["project_ids"] = projects
    result.update(
        scope=scope, window=_fields(data.get("window"), "start_time end_time bucket_width")
    )
    totals = data.get("totals_by_currency")
    if totals is not None:
        if not isinstance(totals, dict):
            raise ValueError("observation currency totals must be an object or null")
        for currency, amount in totals.items():
            try:
                valid = (
                    isinstance(currency, str)
                    and isinstance(amount, str)
                    and Decimal(amount).is_finite()
                )
            except InvalidOperation:
                valid = False
            if not valid:
                raise ValueError("observation amounts must be finite decimal strings")
    result["totals_by_currency"] = totals
    return result


def imported_observations(data: Any) -> dict[str, Any] | None:
    """Whitelist receipt metadata; absent historical observations stay unavailable."""
    if data is None:
        return None
    if not isinstance(data, dict):
        raise ValueError("captured observations must be an object or null")
    balance = _fields(
        data.get("balance"),
        "authoritative_current_usd projected_remaining_usd "
        "external_activity_unaccounted reason observation_age_seconds",
    )
    if balance.get("authoritative_current_usd") is not None:
        raise ValueError("imported observations cannot establish authoritative current credit")
    if balance.get("external_activity_unaccounted") is not True:
        raise ValueError("imported projections must identify unaccounted external activity")
    observation = data["balance"].get("last_observation")
    balance["last_observation"] = (
        None
        if observation is None
        else _fields(observation, "observed_usd observed_at expires_at scope source recorded_at")
    )
    return {"provider": _provider(data.get("provider")), "balance": balance}
