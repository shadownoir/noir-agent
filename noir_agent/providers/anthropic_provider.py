"""Optional Anthropic provider (install with ``pip install 'noir-agent[anthropic]'``).

Uses prompt caching: the system prompt and the tool definitions are marked as cacheable, and cache
read/write token counts are reported in :class:`Usage` so the cost estimate reflects them.
The API key is read from the ``ANTHROPIC_API_KEY`` environment variable only.
"""

from __future__ import annotations

import copy
import os
from typing import Any

from ..core.types import LLMResponse, Message, Usage
from ..redaction import redact
from .base import ProviderError

_RETRYABLE = {"RateLimitError", "APIConnectionError", "APITimeoutError", "InternalServerError", "OverloadedError"}


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, client: Any = None, *, timeout: float = 60.0) -> None:
        if client is None:
            try:
                import anthropic
            except ImportError as exc:
                raise ProviderError("the 'anthropic' package is not installed (pip install 'noir-agent[anthropic]')") from exc
            api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
            if not api_key:
                raise ProviderError("ANTHROPIC_API_KEY is not set")
            client = anthropic.Anthropic(api_key=api_key, timeout=timeout)
        self.client = client

    def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        tools: list[dict[str, Any]],
        max_tokens: int,
        model: str,
    ) -> LLMResponse:
        request: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": messages,
        }
        if tools:
            payload = copy.deepcopy(tools)
            payload[-1]["cache_control"] = {"type": "ephemeral"}  # caches the whole tool block
            request["tools"] = payload

        try:
            response = self.client.messages.create(**request)
        except Exception as exc:  # noqa: BLE001 - classify, never leak the raw exception
            kind = type(exc).__name__
            raise ProviderError(f"{kind}: {redact(str(exc))[:200]}", retryable=kind in _RETRYABLE) from None

        blocks: list[dict[str, Any]] = []
        for block in _get(response, "content", []) or []:
            kind = _get(block, "type")
            if kind == "text":
                blocks.append({"type": "text", "text": _get(block, "text", "")})
            elif kind == "tool_use":
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": _get(block, "id"),
                        "name": _get(block, "name"),
                        "input": dict(_get(block, "input", {}) or {}),
                    }
                )
        raw = _get(response, "usage")
        usage = Usage(
            input_tokens=int(_get(raw, "input_tokens", 0) or 0),
            output_tokens=int(_get(raw, "output_tokens", 0) or 0),
            cache_read_tokens=int(_get(raw, "cache_read_input_tokens", 0) or 0),
            cache_write_tokens=int(_get(raw, "cache_creation_input_tokens", 0) or 0),
        )
        return LLMResponse(blocks, _get(response, "stop_reason", "end_turn") or "end_turn", usage, _get(response, "model", model))
