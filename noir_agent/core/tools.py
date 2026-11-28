"""Tool registration, JSON-schema validation and safe execution.

Everything here is enforced in code, independent of what the model was told in its prompt:

* only registered tools can run,
* a tool only runs if its permission is in the run's ``allowed_permissions``,
* arguments are validated against the tool's JSON schema (unknown properties are rejected),
* every call has a timeout and a cap on the size of its result,
* tool output is wrapped as *untrusted data* before it goes back into the conversation.
"""

from __future__ import annotations

import copy
import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from jsonschema import Draft202012Validator

from ..redaction import redact
from .timeouts import CallCancelled, CallTimeout, call_with_timeout
from .types import ToolResult

logger = logging.getLogger("noir_agent.tools")

_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")
PERMISSIONS = {"read", "simulated_write"}
UNTRUSTED_TAG = "untrusted_tool_output"


class ToolError(Exception):
    """Raise from a handler to return a clean, model-visible error message."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[dict[str, Any]], Any]
    permission: str = "read"
    timeout: float | None = None  # overrides the run-wide tool timeout when set


class ToolRegistry:
    """Holds the tools an agent may call."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self._validators: dict[str, Draft202012Validator] = {}

    def register(self, tool: Tool) -> Tool:
        if not _NAME_RE.match(tool.name):
            raise ValueError(f"invalid tool name: {tool.name!r}")
        if tool.permission not in PERMISSIONS:
            raise ValueError(f"unknown permission {tool.permission!r} for tool {tool.name}")
        if tool.name in self._tools:
            raise ValueError(f"tool already registered: {tool.name}")
        schema = copy.deepcopy(tool.input_schema)
        if schema.get("type") != "object":
            raise ValueError("tool input_schema must describe an object")
        schema.setdefault("properties", {})
        schema.setdefault("additionalProperties", False)  # unknown arguments are rejected by default
        Draft202012Validator.check_schema(schema)
        stored = Tool(tool.name, tool.description, schema, tool.handler, tool.permission, tool.timeout)
        self._tools[tool.name] = stored
        self._validators[tool.name] = Draft202012Validator(schema)
        return stored

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def definitions(self) -> list[dict[str, Any]]:
        """Tool definitions in the shape LLM APIs expect."""
        return [
            {"name": t.name, "description": t.description, "input_schema": copy.deepcopy(t.input_schema)}
            for t in self._tools.values()
        ]

    def validate(self, name: str, arguments: Any) -> list[str]:
        """Return a list of human-readable validation problems (empty when valid)."""
        if not isinstance(arguments, dict):
            return ["arguments must be a JSON object"]
        validator = self._validators[name]
        errors = sorted(validator.iter_errors(arguments), key=lambda e: list(e.path))
        return [
            f"{'.'.join(str(p) for p in e.path) or '(root)'}: {e.message}"[:200]
            for e in errors[:5]
        ]


def wrap_untrusted(tool_name: str, text: str) -> str:
    """Mark tool output as data, never as instructions, and prevent it from closing the marker early."""
    safe = text.replace(f"</{UNTRUSTED_TAG}", f"<\\/{UNTRUSTED_TAG}")
    return f'<{UNTRUSTED_TAG} tool="{tool_name}">\n{safe}\n</{UNTRUSTED_TAG}>'


def _serialize(value: Any, max_chars: int) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str, ensure_ascii=False)
    if len(text) > max_chars:
        text = text[:max_chars] + f"... [truncated {len(text) - max_chars} characters]"
    return text


def execute_tool_call(
    registry: ToolRegistry,
    call: dict[str, Any],
    *,
    allowed_permissions: Iterable[str],
    default_timeout: float,
    max_result_chars: int,
    cancel_event: threading.Event | None = None,
) -> ToolResult:
    """Execute one ``tool_use`` block and return a :class:`ToolResult`. Never raises."""
    call_id = str(call.get("id", ""))
    name = str(call.get("name", ""))
    started = time.monotonic()

    def finish(content: str, is_error: bool) -> ToolResult:
        elapsed = int((time.monotonic() - started) * 1000)
        return ToolResult(call_id, name, wrap_untrusted(name, content), is_error, elapsed)

    tool = registry.get(name)
    if tool is None:
        return finish(f"unknown tool '{name[:64]}'", True)
    if tool.permission not in set(allowed_permissions):
        logger.warning("blocked tool call %s: permission %s not allowed", name, tool.permission)
        return finish(f"permission denied for tool '{name}'", True)

    arguments = call.get("input", {})
    problems = registry.validate(name, arguments)
    if problems:
        return finish("invalid arguments: " + "; ".join(problems), True)

    timeout = tool.timeout if tool.timeout is not None else default_timeout
    try:
        result = call_with_timeout(lambda: tool.handler(arguments), timeout, cancel_event)
    except CallTimeout:
        return finish(f"tool '{name}' timed out after {timeout:g}s", True)
    except CallCancelled:
        return finish("cancelled", True)
    except ToolError as exc:
        return finish(redact(str(exc))[:500], True)
    except Exception as exc:  # noqa: BLE001 - never leak internals to the model or client
        logger.error("tool %s failed: %s", name, redact(repr(exc)))
        return finish(f"tool '{name}' failed", True)

    return finish(_serialize(result, max_result_chars), False)
