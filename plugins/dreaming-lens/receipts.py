"""Allowlisted numeric usage only; provider-controlled strings never enter the journal."""

from __future__ import annotations

from importlib import import_module
from typing import Any


def counts(value: Any, fields: tuple[str, ...]) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    return {
        name: value[name]
        for name in fields
        if type(value.get(name)) is int and 0 <= value[name] <= 2**63 - 1
    }


def receipt(model: str, operation: str, source: Any, state: str) -> dict[str, Any]:
    raw = source.get("usage") if isinstance(source, dict) else None
    usage: dict[str, Any] | None = None
    if isinstance(raw, dict):
        usage = dict(counts(raw, ("input_tokens", "output_tokens", "total_tokens")))
        details: dict[str, Any] = counts(
            raw.get("input_tokens_details"), ("text_tokens", "image_tokens", "cached_tokens")
        )
        nested = raw.get("input_tokens_details")
        cached = counts(
            nested.get("cached_tokens_details") if isinstance(nested, dict) else None,
            ("text_tokens", "image_tokens"),
        )
        if cached:
            details["cached_tokens_details"] = cached
        if details:
            usage["input_tokens_details"] = details
        output = counts(raw.get("output_tokens_details"), ("text_tokens", "image_tokens"))
        if output:
            usage["output_tokens_details"] = output
    return {
        "model": model,
        "operation": operation,
        "status": state,
        "usage": usage,
        "estimate": import_module(f"{__package__}.runtime.images.pricing")
        .estimate_image_usage(model, usage)
        .to_dict(),
        "request_id": None,
        "recorded": True,
    }
