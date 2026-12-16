"""Validate and minimize administrative records before persisting them."""

from __future__ import annotations

from decimal import Decimal
from typing import Any


def _integer(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("invalid provider integer")
    return int(value)


def _dimensions(row: dict[str, Any], names: tuple[str, ...]) -> dict[str, Any]:
    result = {}
    for name in names:
        value = row.get(name)
        if value is not None and not isinstance(value, str):
            raise ValueError("invalid provider dimension")
        result[name] = value
    return result


def _cost(row: dict[str, Any]) -> dict[str, Any]:
    result = _dimensions(row, ("project_id", "line_item"))
    amount = row.get("amount")
    result["amount"] = None
    if amount is None:
        return result
    value, currency = amount.get("value"), amount.get("currency")
    if currency is not None and (
        not isinstance(currency, str)
        or len(currency) != 3
        or not currency.isascii()
        or not currency.isalpha()
    ):
        raise ValueError("invalid provider currency")
    if value is not None:
        if not isinstance(value, (int, Decimal)) or isinstance(value, bool):
            raise ValueError("invalid provider monetary value")
        value = Decimal(value)
        if not value.is_finite():
            raise ValueError("invalid provider monetary value")
    result["amount"] = {
        "value": str(value) if value is not None else None,
        "currency": currency.lower() if currency else None,
    }
    return result


def normalize_bucket(bucket: Any, kind: str, projects: list[str]) -> dict[str, Any]:
    if not isinstance(bucket, dict) or bucket.get("object") != "bucket":
        raise ValueError("invalid provider bucket")
    start, end = _integer(bucket["start_time"]), _integer(bucket["end_time"])
    if start >= end or not isinstance(bucket["results"], list):
        raise ValueError("invalid provider bucket")
    rows = []
    for row in bucket["results"]:
        expected = (
            "organization.costs.result" if kind == "costs" else "organization.usage.images.result"
        )
        if not isinstance(row, dict) or row.get("object") != expected:
            raise ValueError("invalid provider result")
        if projects and row.get("project_id") not in projects:
            raise ValueError("provider result outside requested project scope")
        if kind == "costs":
            rows.append(_cost(row))
        else:
            rows.append(
                {
                    **_dimensions(row, ("project_id", "model", "source", "size")),
                    "images": _integer(row["images"]),
                    "num_model_requests": _integer(row["num_model_requests"]),
                }
            )
    return {"start_time": start, "end_time": end, "results": rows}


def normalize_page(data: Any, kind: str, projects: list[str]) -> list[dict[str, Any]]:
    if (
        not isinstance(data, dict)
        or data.get("object") != "page"
        or type(data.get("has_more")) is not bool
        or not isinstance(data.get("data"), list)
    ):
        raise ValueError("invalid provider page")
    return [normalize_bucket(bucket, kind, projects) for bucket in data["data"]]


def cost_totals(buckets: list[dict[str, Any]]) -> dict[str, str] | None:
    totals: dict[str, Decimal] = {}
    for bucket in buckets:
        for row in bucket["results"]:
            amount = row["amount"]
            if amount is None or amount["value"] is None or amount["currency"] is None:
                return None
            currency = amount["currency"]
            totals[currency] = totals.get(currency, Decimal(0)) + Decimal(amount["value"])
    return {currency: str(total) for currency, total in totals.items()}
