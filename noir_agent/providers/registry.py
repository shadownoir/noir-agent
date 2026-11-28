"""Provider selection by name. Optional providers are imported lazily."""

from __future__ import annotations

from ..config import Settings
from .base import Provider

AVAILABLE = ("mock", "anthropic")


def create_provider(name: str, settings: Settings) -> Provider:
    name = (name or "mock").lower()
    if name == "mock":
        from .mock import MockProvider

        return MockProvider()
    if name == "anthropic":
        from .anthropic_provider import AnthropicProvider

        return AnthropicProvider(timeout=settings.llm_timeout_seconds)
    raise ValueError(f"unknown provider '{name}'. Available: {', '.join(AVAILABLE)}")
