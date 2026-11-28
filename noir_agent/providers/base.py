"""Provider abstraction: anything that can turn a conversation into an :class:`LLMResponse`."""

from __future__ import annotations

from typing import Any, Protocol

from ..core.types import LLMResponse, Message


class ProviderError(Exception):
    """A provider failed. ``retryable`` marks transient failures (rate limits, timeouts)."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class Provider(Protocol):
    name: str

    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        tools: list[dict[str, Any]],
        max_tokens: int,
        model: str,
    ) -> LLMResponse:
        """Return the model's next turn."""
        ...
