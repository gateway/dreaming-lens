"""Image API standard-rate snapshot, independently verified 2026-12-01."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..accounting.estimates import CostEstimate
from .options import MODELS

PRICING_VERSION = "openai-images-standard-2026-12-01"
PRICING_DATE = "2026-12-01"
SVG_PRICING_VERSION = "openai-images-luna-standard-2026-12-02"
SVG_PRICING_DATE = "2026-12-02"


def _count(data: dict[str, Any], key: str) -> int:
    value = data.get(key)
    if type(value) is not int or value < 0:
        raise ValueError("missing or invalid token count")
    return value


def _usage_counts(usage: dict[str, Any]) -> dict[str, int]:
    details = usage.get("input_tokens_details")
    if not isinstance(details, dict):
        raise ValueError("missing input modality breakdown")
    text, image = _count(details, "text_tokens"), _count(details, "image_tokens")
    if text + image != _count(usage, "input_tokens"):
        raise ValueError("input modality totals disagree")
    cached_text, cached_image = _cached_counts(details, text, image)
    output = _count(usage, "output_tokens")
    output_details = usage.get("output_tokens_details")
    if output_details is not None and (
        not isinstance(output_details, dict)
        or _count(output_details, "text_tokens") != 0
        or _count(output_details, "image_tokens") != output
    ):
        raise ValueError("unpriced or inconsistent output modalities")
    if _count(usage, "total_tokens") != _count(usage, "input_tokens") + output:
        raise ValueError("token totals disagree")
    return {
        "text_input": text - cached_text,
        "image_input": image - cached_image,
        "cached_text_input": cached_text,
        "cached_image_input": cached_image,
        "image_output": output,
    }


def validate_image_usage(usage: dict[str, Any] | None) -> str | None:
    """Return a usage problem independently of any current or historical rates."""
    if usage is None:
        return "Missing raw usage."
    if "responses" in usage:
        from .conversation_pricing import session_costs

        return (
            None
            if session_costs(MODELS[0], usage)["unknown_components"] == 0
            else "Incomplete session usage."
        )
    try:
        _usage_counts(usage)
        if "svg_usage" in usage or "svg_cost_completeness" in usage:
            _svg_author_counts(usage.get("svg_usage"))
    except ValueError as exc:
        return str(exc)
    return None


def _cached_counts(details: dict[str, Any], text: int, image: int) -> tuple[int, int]:
    cached = details.get("cached_tokens", 0)
    if type(cached) is not int or cached < 0:
        raise ValueError("invalid cached token count")
    breakdown = details.get("cached_tokens_details")
    if breakdown is None and cached == 0:
        return 0, 0
    if not isinstance(breakdown, dict):
        raise ValueError("cached inputs need a modality breakdown")
    cached_text = _count(breakdown, "text_tokens")
    cached_image = _count(breakdown, "image_tokens")
    if cached_text + cached_image != cached or cached_text > text or cached_image > image:
        raise ValueError("cached modality totals disagree")
    return cached_text, cached_image


def estimate_image_usage(model: str, usage: dict[str, Any] | None) -> CostEstimate:
    if usage is not None and "responses" in usage:
        from .conversation_pricing import estimate_session_usage

        return estimate_session_usage(model, usage)
    version = PRICING_VERSION if model in MODELS else None
    date = PRICING_DATE if version else None
    svg = usage is not None and ("svg_usage" in usage or "svg_cost_completeness" in usage)
    if version is not None and svg:
        version, date = SVG_PRICING_VERSION, SVG_PRICING_DATE
    if version is None or usage is None:
        return CostEstimate(None, version, date, "Missing usage or unknown model rates.")
    if "streaming_preview_cost" in usage:
        return CostEstimate(
            None,
            version,
            date,
            "Preview surcharge inclusion in reported usage is unverified; total cost unknown.",
        )
    try:
        counts = _usage_counts(usage)
        rates = {
            "text_input": "5",
            "image_input": "8",
            "cached_text_input": "1.25",
            "cached_image_input": "2",
            "image_output": "30",
        }
        cost = sum(
            (Decimal(counts[category]) * Decimal(rate) for category, rate in rates.items()),
            start=Decimal(0),
        ) / Decimal(1_000_000)
        if svg:
            cost += _svg_author_cost(usage.get("svg_usage"))
    except ValueError as exc:
        return CostEstimate(None, version, date, str(exc))
    return CostEstimate(
        cost, version, date, "Calculated from reported tokens; not an invoiced charge."
    )


def _svg_author_counts(usage: Any) -> tuple[str, int, int]:
    # Direct Images author usage has no documented cache/modality split. Do not
    # guess discounts or silently ignore new billable categories in another shape.
    fields = {"model", "input_tokens", "output_tokens", "reasoning_tokens", "total_tokens"}
    if not isinstance(usage, dict) or set(usage) != fields:
        raise ValueError("Incomplete SVG cost: missing or unsupported author usage fields.")
    if not isinstance(usage["model"], str) or not usage["model"].strip():
        raise ValueError("Incomplete SVG cost: missing author model.")
    inputs, outputs = _count(usage, "input_tokens"), _count(usage, "output_tokens")
    if inputs + outputs != _count(usage, "total_tokens"):
        raise ValueError("Incomplete SVG cost: author token totals disagree.")
    if _count(usage, "reasoning_tokens") > outputs:
        raise ValueError("Incomplete SVG cost: reasoning exceeds author output tokens.")
    return usage["model"], inputs, outputs


def _svg_author_cost(usage: Any) -> Decimal:
    model, inputs, outputs = _svg_author_counts(usage)
    if model != "gpt-6-luna":
        raise ValueError("Incomplete SVG cost: unknown author model rates.")
    # Reasoning is a subset of output, never an additional token charge. Luna
    # vision input tokens use its input rate; no second image rate is added.
    input_rate, output_rate = (
        (Decimal("0.20"), Decimal("0.75"))
        if inputs > 272_000
        else (Decimal("0.10"), Decimal("0.50"))
    )
    return (inputs * input_rate + outputs * output_rate) / Decimal(1_000_000)


def preflight_estimate() -> dict[str, Any]:
    return CostEstimate(
        None,
        PRICING_VERSION,
        PRICING_DATE,
        "Request token usage is not known before generation; no bounded total.",
    ).to_dict()
