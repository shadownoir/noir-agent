"""Shared test helpers: scripted providers and small registries. Fictional data only."""

from __future__ import annotations

import itertools
import threading
from typing import Any, Callable

from noir_agent.core.agent import Agent, AgentLimits, CancelToken
from noir_agent.core.state import RunState
from noir_agent.core.tools import Tool, ToolRegistry
from noir_agent.core.types import LLMResponse, Usage
from noir_agent.core.usage import UsageTracker

_ids = itertools.count(1)


def tool_use(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"type": "tool_use", "id": f"t{next(_ids)}", "name": name, "input": arguments or {}}


def reply(text: str = "", calls: list[dict[str, Any]] | None = None, usage: Usage | None = None) -> LLMResponse:
    blocks: list[dict[str, Any]] = [{"type": "text", "text": text}] if text else []
    blocks.extend(calls or [])
    return LLMResponse(blocks, "tool_use" if calls else "end_turn", usage or Usage(input_tokens=10, output_tokens=5), "scripted")


class ScriptedProvider:
    """Plays back a list of responses (or callables that build one from the messages)."""

    name = "scripted"

    def __init__(self, steps: list[Any], *, repeat_last: bool = False) -> None:
        self.steps = list(steps)
        self.repeat_last = repeat_last
        self.calls = 0
        self.seen_messages: list[list[dict]] = []
        self._lock = threading.Lock()

    def complete(self, *, system, messages, tools, max_tokens, model):
        with self._lock:
            index = min(self.calls, len(self.steps) - 1) if self.repeat_last else self.calls
            self.calls += 1
            self.seen_messages.append(messages)
        step = self.steps[index]
        return step(messages) if callable(step) else step


class LoopingProvider:
    """Always asks for one more tool call; used to prove that limits stop a runaway agent."""

    name = "looping"

    def __init__(self, tool: str = "ping", usage: Usage | None = None) -> None:
        self.tool = tool
        self.usage = usage or Usage(input_tokens=10, output_tokens=5)
        self.calls = 0

    def complete(self, *, system, messages, tools, max_tokens, model):
        self.calls += 1
        return reply("again", [tool_use(self.tool)], self.usage)


def make_registry(extra: list[Tool] | None = None, sleep: Callable[[], None] | None = None) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(Tool("ping", "Returns pong.", {"type": "object", "properties": {}}, lambda a: {"pong": True}))
    registry.register(
        Tool(
            "echo",
            "Echoes a message.",
            {"type": "object", "properties": {"message": {"type": "string", "maxLength": 50}}, "required": ["message"]},
            lambda a: {"echo": a["message"]},
        )
    )
    registry.register(
        Tool(
            "write_note",
            "A simulated write.",
            {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
            lambda a: {"saved": a["text"]},
            permission="simulated_write",
        )
    )
    for tool in extra or []:
        registry.register(tool)
    return registry


def run_agent(
    provider,
    registry: ToolRegistry | None = None,
    *,
    limits: AgentLimits | None = None,
    task: str = "do the thing",
    cancel_after: float | None = None,
    allowed_permissions=("read", "simulated_write"),
):
    """Run an agent synchronously; returns (status, reason, state, tracker)."""
    agent = Agent(provider, registry or make_registry(), "system", limits or AgentLimits(), model="test", allowed_permissions=allowed_permissions)
    state = RunState()
    state.begin(task, agent.limits.max_iterations)
    token = CancelToken()
    tracker = UsageTracker({"input": 3.0, "output": 15.0, "cache_read": 0.3, "cache_write": 3.75})
    if cancel_after is not None:
        threading.Timer(cancel_after, token.cancel, args=("user",)).start()
    status, reason = agent.run(task, state, token, tracker)
    return status, reason, state, tracker
