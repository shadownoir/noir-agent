"""Wires settings, provider, demo tools and the agent into a runner."""

from __future__ import annotations

from .config import Settings
from .core.agent import Agent, AgentLimits
from .core.runner import AgentRunner
from .core.usage import resolve_pricing
from .demo.market import SimulatedMarket
from .demo.prompts import DEMO_SYSTEM_PROMPT
from .demo.tools import build_demo_registry
from .providers.registry import create_provider


def limits_from_settings(settings: Settings) -> AgentLimits:
    return AgentLimits(
        max_iterations=settings.max_iterations,
        max_tool_calls=settings.max_tool_calls,
        max_runtime_seconds=settings.max_runtime_seconds,
        tool_timeout_seconds=settings.tool_timeout_seconds,
        llm_timeout_seconds=settings.llm_timeout_seconds,
        max_total_tokens=settings.max_total_tokens,
        max_tool_result_chars=settings.max_tool_result_chars,
        max_parallel_tools=settings.max_parallel_tools,
        context_token_budget=settings.context_token_budget,
        max_output_tokens=settings.max_output_tokens,
    )


def build_runner(settings: Settings, provider=None) -> AgentRunner:
    """Build the demo runner. ``provider`` may be injected (tests); otherwise it comes from settings."""
    provider = provider or create_provider(settings.provider, settings)
    registry = build_demo_registry(SimulatedMarket())
    agent = Agent(
        provider,
        registry,
        DEMO_SYSTEM_PROMPT,
        limits_from_settings(settings),
        model=settings.model,
    )
    return AgentRunner(
        agent,
        resolve_pricing(provider.name),
        stall_timeout=settings.stall_timeout_seconds,
        max_recoveries=settings.max_recoveries,
    )
