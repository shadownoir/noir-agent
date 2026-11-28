"""Context pruning.

Keeps the conversation under a token budget while preserving what an LLM API requires:
``tool_use`` and ``tool_result`` blocks must stay paired, and the first message (the task) is kept.

Strategy, applied only while the estimate is over budget:

1. truncate large ``tool_result`` payloads in older messages;
2. drop the oldest assistant/tool_result exchanges as whole units, leaving a short note.
"""

from __future__ import annotations

import copy
import json
from typing import Any

from .types import Message

CHARS_PER_TOKEN = 4
NOTE_PREFIX = "[context pruned: "


def estimate_tokens(messages: list[Message]) -> int:
    """Cheap token estimate (about four characters per token plus per-message overhead)."""
    chars = 0
    for message in messages:
        content = message.get("content", "")
        if isinstance(content, str):
            chars += len(content)
            continue
        for block in content:
            kind = block.get("type")
            if kind == "text":
                chars += len(block.get("text", ""))
            elif kind == "tool_use":
                chars += len(block.get("name", "")) + len(json.dumps(block.get("input", {}), default=str))
            elif kind == "tool_result":
                chars += len(str(block.get("content", "")))
    return chars // CHARS_PER_TOKEN + 4 * len(messages)


def _tool_use_ids(message: Message) -> set[str]:
    content = message.get("content", [])
    if isinstance(content, str):
        return set()
    return {b["id"] for b in content if b.get("type") == "tool_use" and "id" in b}


def _tool_result_ids(message: Message) -> set[str]:
    content = message.get("content", [])
    if isinstance(content, str):
        return set()
    return {b["tool_use_id"] for b in content if b.get("type") == "tool_result" and "tool_use_id" in b}


def validate_pairs(messages: list[Message]) -> bool:
    """True when every tool_result has an earlier tool_use and every tool_use is answered."""
    open_calls: set[str] = set()
    for message in messages:
        uses, results = _tool_use_ids(message), _tool_result_ids(message)
        if not results <= open_calls:
            return False
        open_calls -= results
        open_calls |= uses
    return not open_calls or messages[-1].get("role") == "assistant"


def _truncate_results(message: Message, max_chars: int) -> Message:
    content = message.get("content", [])
    if isinstance(content, str):
        return message
    changed = False
    new_blocks = []
    for block in content:
        if block.get("type") == "tool_result" and len(str(block.get("content", ""))) > max_chars:
            text = str(block["content"])
            block = {**block, "content": text[:max_chars] + f"... [pruned {len(text) - max_chars} characters]"}
            changed = True
        new_blocks.append(block)
    return {**message, "content": new_blocks} if changed else message


def prune_messages(
    messages: list[Message],
    max_tokens: int,
    *,
    keep_last: int = 4,
    tool_result_chars: int = 600,
) -> list[Message]:
    """Return a pruned copy of ``messages`` (the input is never modified)."""
    result = copy.deepcopy(messages)
    if len(result) <= 2 or estimate_tokens(result) <= max_tokens:
        return result

    # 1. shrink old tool results, keeping the most recent messages intact
    boundary = max(1, len(result) - keep_last)
    for i in range(1, boundary):
        result[i] = _truncate_results(result[i], tool_result_chars)
    if estimate_tokens(result) <= max_tokens:
        return result

    # 2. drop the oldest exchanges as units: an assistant message together with the user message that
    #    answers it, so tool_use/tool_result pairs are never split
    dropped = 0
    while len(result) > keep_last + 1 and estimate_tokens(result) > max_tokens:
        count = 2 if result[1].get("role") == "assistant" and len(result) > 3 else 1
        del result[1 : 1 + count]
        dropped += count

    if dropped:
        first = result[0]
        note = {"type": "text", "text": f"{NOTE_PREFIX}{dropped} earlier messages were removed to fit the context budget]"}
        content = first.get("content", [])
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        result[0] = {**first, "content": [*content, note]}
    return result
