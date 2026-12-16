"""Domain-independent decimal estimates, distinct from provider-reported charges."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any


def money(value: str) -> Decimal:
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("amount must be a finite nonnegative decimal string") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError("amount must be a finite nonnegative decimal string")
    return amount


@dataclass(frozen=True)
class CostEstimate:
    estimated_usd: Decimal | None
    pricing_version: str | None
    pricing_date: str | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": "estimated" if self.estimated_usd is not None else "unknown",
            "estimated_usd": str(self.estimated_usd) if self.estimated_usd is not None else None,
            "pricing_version": self.pricing_version,
            "pricing_date": self.pricing_date,
            "currency": "USD",
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CostEstimate:
        amount = data.get("estimated_usd")
        if amount is not None and not isinstance(amount, str):
            raise ValueError("manifest estimates must use decimal strings")
        if amount is not None and (
            not isinstance(data.get("pricing_version"), str)
            or not isinstance(data.get("pricing_date"), str)
        ):
            raise ValueError("manifest estimate needs pricing version and date")
        return cls(
            money(amount) if amount is not None else None,
            data.get("pricing_version"),
            data.get("pricing_date"),
            "Preserved estimate from an explicitly imported manifest.",
        )
