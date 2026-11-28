"""The agent loop.

One run = repeated "ask the model, run the tools it asked for, feed results back" turns, with every
resource bounded in code: iterations, tool calls, wall-clock time, tokens, per-call timeouts, tool
permissions and cooperative cancellation. Nothing here depends on the model behaving.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Iterable

from ..providers.base import Provider, ProviderError
from ..redaction import redact
from .pruner import estimate_tokens, prune_messages
from .state import RunState
from .timeouts import CallCancelled, CallTimeout, call_with_timeout
from .tools import ToolRegistry, execute_tool_call
from .types import Message, ToolResult
from .usage import UsageTracker

logger = logging.getLogger("noir_agent.agent")


@dataclass
class AgentLimits:
    max_iterations: int = 8
    max_tool_calls: int = 40
    max_runtime_seconds: float = 120.0
    tool_timeout_seconds: float = 10.0
    llm_timeout_seconds: float = 60.0
    max_total_tokens: int = 200_000
    max_tool_result_chars: int = 6000
    max_parallel_tools: int = 4
    context_token_budget: int = 60_000
    max_output_tokens: int = 2048


class CancelToken:
    """Cooperative cancellation shared by the agent, the runner and the watchdog."""

    def __init__(self) -> None:
        self.event = threading.Event()
        self.reason = ""

    def cancel(self, reason: str = "cancelled") -> None:
        if not self.event.is_set():
            self.reason = reason
            self.event.set()

    @property
    def cancelled(self) -> bool:
        return self.event.is_set()


class _Stop(Exception):
    def __init__(self, status: str, reason: str = "", error: str = "") -> None:
        super().__init__(reason or status)
        self.status = status
        self.reason = reason
        self.error = error


def _summarize_args(arguments: Any) -> str:
    try:
        return redact(json.dumps(arguments, default=str, ensure_ascii=False))[:300]
    except (TypeError, ValueError):
        return "<unserializable>"


class Agent:
    """Runs one task against a provider and a tool registry."""

    def __init__(
        self,
        provider: Provider,
        registry: ToolRegistry,
        system_prompt: str,
        limits: AgentLimits | None = None,
        *,
        model: str = "",
        allowed_permissions: Iterable[str] = ("read", "simulated_write"),
    ) -> None:
        self.provider = provider
        self.registry = registry
        self.system_prompt = system_prompt
        self.limits = limits or AgentLimits()
        self.model = model
        self.allowed_permissions = frozenset(allowed_permissions)

    # ------------------------------------------------------------------------------------------
    def run(self, task: str, state: RunState, token: CancelToken, tracker: UsageTracker) -> tuple[str, str]:
        """Execute ``task``. Returns ``(status, reason)``; never raises for expected conditions."""
        limits = self.limits
        started = time.monotonic()
        messages: list[Message] = [{"role": "user", "content": [{"type": "text", "text": task}]}]
        tool_calls_total = 0

        try:
            for iteration in range(1, limits.max_iterations + 1):
                self._check_stop(token, started, tracker)
                state.set_iteration(iteration)
                state.event("iteration", n=iteration)

                context = prune_messages(messages, limits.context_token_budget)
                if len(context) < len(messages):
                    state.event("context_pruned", removed=len(messages) - len(context), tokens=estimate_tokens(context))

                response = self._ask_model(context, state, token, started)
                tracker.record(response.usage)
                state.set_usage(tracker.snapshot())
                if response.text:
                    state.event("assistant", text=response.text)

                blocks = response.blocks or [{"type": "text", "text": "(no content)"}]
                messages.append({"role": "assistant", "content": blocks})

                calls = response.tool_calls
                if not calls:
                    state.event("final", text=response.text)
                    return "completed", "model finished"

                if tool_calls_total + len(calls) > limits.max_tool_calls:
                    raise _Stop("limit_reached", f"tool call limit ({limits.max_tool_calls}) reached")
                self._check_stop(token, started, tracker)

                results = self._run_tools(calls, state, token)
                tool_calls_total += len(calls)
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": r.tool_use_id,
                                "content": r.content,
                                "is_error": r.is_error,
                            }
                            for r in results
                        ],
                    }
                )
                state.heartbeat()

            raise _Stop("limit_reached", f"iteration limit ({limits.max_iterations}) reached")
        except _Stop as stop:
            if stop.error:
                state.event("error", message=stop.error)
            return stop.status, stop.reason or stop.status
        except Exception as exc:  # noqa: BLE001 - last line of defence; details stay in the log
            logger.exception("unexpected agent failure: %s", redact(repr(exc)))
            state.event("error", message="internal error")
            return "failed", "internal error"

    # ------------------------------------------------------------------------------------------
    def _check_stop(self, token: CancelToken, started: float, tracker: UsageTracker) -> None:
        if token.cancelled:
            status = "stalled" if token.reason == "watchdog" else "cancelled"
            raise _Stop(status, token.reason)
        if time.monotonic() - started > self.limits.max_runtime_seconds:
            raise _Stop("limit_reached", f"runtime limit ({self.limits.max_runtime_seconds:g}s) reached")
        if tracker.usage.total_tokens >= self.limits.max_total_tokens:
            raise _Stop("limit_reached", f"token budget ({self.limits.max_total_tokens}) reached")

    def _ask_model(self, context: list[Message], state: RunState, token: CancelToken, started: float):
        limits = self.limits
        remaining = limits.max_runtime_seconds - (time.monotonic() - started)
        timeout = max(0.1, min(limits.llm_timeout_seconds, remaining))
        last_error = ""
        for attempt in (1, 2):
            try:
                return call_with_timeout(
                    lambda: self.provider.complete(
                        system=self.system_prompt,
                        messages=context,
                        tools=self.registry.definitions(),
                        max_tokens=limits.max_output_tokens,
                        model=self.model,
                    ),
                    timeout,
                    token.event,
                )
            except CallCancelled:
                status = "stalled" if token.reason == "watchdog" else "cancelled"
                raise _Stop(status, token.reason) from None
            except CallTimeout:
                raise _Stop("failed", "model call timed out", error="model call timed out") from None
            except ProviderError as exc:
                last_error = redact(str(exc))[:300]
                if exc.retryable and attempt == 1:
                    state.event("retry", reason=last_error)
                    time.sleep(0.5)
                    continue
                raise _Stop("failed", "provider error", error=f"provider error: {last_error}") from None
        raise _Stop("failed", "provider error", error=f"provider error: {last_error}")

    def _run_tools(self, calls: list[dict[str, Any]], state: RunState, token: CancelToken) -> list[ToolResult]:
        limits = self.limits
        for call in calls:
            state.event("tool_call", name=call.get("name", ""), arguments=_summarize_args(call.get("input", {})))

        def run_one(call: dict[str, Any]) -> ToolResult:
            return execute_tool_call(
                self.registry,
                call,
                allowed_permissions=self.allowed_permissions,
                default_timeout=limits.tool_timeout_seconds,
                max_result_chars=limits.max_tool_result_chars,
                cancel_event=token.event,
            )

        workers = max(1, min(limits.max_parallel_tools, len(calls)))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="noir-tool") as pool:
            results = list(pool.map(run_one, calls))

        for result in results:
            state.event(
                "tool_result",
                name=result.name,
                ok=not result.is_error,
                ms=result.duration_ms,
                preview=result.content[:300],
            )
        return results
