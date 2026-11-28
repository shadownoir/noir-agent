"""Token usage and cost estimation.

Prices are *estimates in USD per million tokens* and change over time. They are only used for the
cost figure shown in the UI. Override them with the ``NOIR_PRICING_JSON`` environment variable, for
example ``{"input": 3.0, "output": 15.0, "cache_read": 0.3, "cache_write": 3.75}``.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from .types import Usage

# Rough list prices for Sonnet-class models; verify against your provider before relying on them.
DEFAULT_PRICING = {"input": 3.0, "output": 15.0, "cache_read": 0.30, "cache_write": 3.75}
FREE_PRICING = {"input": 0.0, "output": 0.0, "cache_read": 0.0, "cache_write": 0.0}


def resolve_pricing(provider_name: str) -> dict[str, float]:
    """Pricing for a provider: free for the mock provider, env override, otherwise the defaults."""
    if provider_name == "mock":
        return dict(FREE_PRICING)
    raw = os.environ.get("NOIR_PRICING_JSON", "").strip()
    if raw:
        try:
            data = json.loads(raw)
            return {k: float(data.get(k, DEFAULT_PRICING[k])) for k in DEFAULT_PRICING}
        except (ValueError, TypeError, AttributeError):
            pass
    return dict(DEFAULT_PRICING)


def estimate_cost(usage: Usage, pricing: dict[str, float]) -> float:
    per_million = 1_000_000
    return round(
        usage.input_tokens / per_million * pricing["input"]
        + usage.output_tokens / per_million * pricing["output"]
        + usage.cache_read_tokens / per_million * pricing["cache_read"]
        + usage.cache_write_tokens / per_million * pricing["cache_write"],
        6,
    )


@dataclass
class UsageTracker:
    """Accumulates token usage for one run and prices it."""

    pricing: dict[str, float]

    def __post_init__(self) -> None:
        self.usage = Usage()
        self.requests = 0

    def record(self, usage: Usage) -> None:
        self.usage.add(usage)
        self.requests += 1

    @property
    def cost(self) -> float:
        return estimate_cost(self.usage, self.pricing)

    def snapshot(self) -> dict:
        data: dict = dict(self.usage.as_dict())
        data["requests"] = self.requests
        data["estimated_cost_usd"] = self.cost
        return data
