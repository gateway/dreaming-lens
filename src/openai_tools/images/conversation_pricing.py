"""Separate Responses/tool estimates; never add nested reasoning or aggregate usage twice."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..accounting.estimates import CostEstimate
from .pricing import _count, estimate_image_usage

VERSION = "openai-responses-images-standard-2026-12-02"
DATE = "2026-12-02"
SOURCE = "https://developers.openai.com/api/docs/pricing"


def _model_cost(data: Any) -> CostEstimate:
    if not isinstance(data, dict):
        return CostEstimate(None, VERSION, DATE, "Missing mainline usage envelope.")
    usage = data.get("usage")
    if (
        data.get("model") != "gpt-6-luna"
        or data.get("service_tier") != "default"
        or not isinstance(usage, dict)
    ):
        return CostEstimate(
            None, VERSION, DATE, "Missing mainline usage or unverified model/tier rates."
        )
    try:
        inputs, outputs = _count(usage, "input_tokens"), _count(usage, "output_tokens")
        details, output_details = (
            usage.get("input_tokens_details"),
            usage.get("output_tokens_details"),
        )
        if not isinstance(details, dict) or not isinstance(output_details, dict):
            raise ValueError("Missing mainline cache/reasoning details.")
        cached = _count(details, "cached_tokens")
        if (
            cached > inputs
            or _count(output_details, "reasoning_tokens") > outputs
            or inputs + outputs != _count(usage, "total_tokens")
        ):
            raise ValueError("Inconsistent mainline usage totals.")
        if _has_cache_writes(details):
            raise ValueError("Mainline cache write usage needs a verified duration breakdown.")
        factor = Decimal(2) if inputs > 272_000 else Decimal(1)
        output_rate = Decimal("0.75") if inputs > 272_000 else Decimal("0.50")
        amount = (
            (inputs - cached) * Decimal("0.10") * factor
            + cached * Decimal("0.01") * factor
            + outputs * output_rate
        ) / Decimal(1_000_000)
    except ValueError as exc:
        return CostEstimate(None, VERSION, DATE, str(exc))
    return CostEstimate(
        amount,
        VERSION,
        DATE,
        "Reported mainline tokens, reasoning included in output; not invoice.",
    )


def session_costs(model: str, usage: dict[str, Any]) -> dict[str, Any]:
    components = {"mainline": _model_cost(usage.get("responses", {})).to_dict()}
    tools = usage.get("tool_usage")
    tool_usage = tools.get("image_gen") if isinstance(tools, dict) else None
    if not isinstance(tool_usage, dict):
        tool_usage = None
    components["image_tool"] = estimate_image_usage(model, tool_usage).to_dict()
    known = sum(
        (
            Decimal(item["estimated_usd"])
            for item in components.values()
            if item["estimated_usd"] is not None
        ),
        Decimal(0),
    )
    unknown = sum(item["estimated_usd"] is None for item in components.values())
    return {
        "components": components,
        "known_estimated_usd": str(known),
        "unknown_components": unknown,
        "estimated_usd": None if unknown else str(known),
        "pricing_version": VERSION,
        "pricing_date": DATE,
        "source": SOURCE,
        "reason": "Mainline usage plus tool_usage.image_gen once; item usage is retained only. "
        "Retained context is billable. Local estimates, not invoices or remaining credit.",
    }


def _has_cache_writes(details: dict[str, Any]) -> bool:
    for key, value in details.items():
        if "write" in key or "creation" in key:
            if isinstance(value, dict):
                if any(value.values()):
                    return True
            elif value != 0:
                return True
    return False


def estimate_session_usage(model: str, usage: dict[str, Any]) -> CostEstimate:
    costs = session_costs(model, usage)
    amount = costs["estimated_usd"]
    return CostEstimate(
        Decimal(amount) if amount is not None else None, VERSION, DATE, costs["reason"]
    )
