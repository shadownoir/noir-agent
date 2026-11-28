import time

from noir_agent.core.agent import AgentLimits
from noir_agent.core.tools import Tool, ToolRegistry
from noir_agent.core.types import Usage
from noir_agent.providers.base import ProviderError
from noir_agent.providers.mock import MockProvider
from noir_agent.demo.market import SimulatedMarket
from noir_agent.demo.tools import build_demo_registry
from helpers import LoopingProvider, ScriptedProvider, make_registry, reply, run_agent, tool_use


FAKE_KEY = "sk-" + "ant-" + "FAKE" * 9  # obviously fictional, assembled at runtime


def kinds(state):
    return [e["kind"] for e in state.snapshot()["events"]]


def test_agent_completes_with_mock_provider_on_the_simulated_market():
    registry = build_demo_registry(SimulatedMarket())
    status, reason, state, tracker = run_agent(MockProvider(), registry, task="Scan the market and place a paper order")
    assert status == "completed"
    snap = state.snapshot()
    names = [e["name"] for e in snap["events"] if e["kind"] == "tool_call"]
    assert {"list_markets", "get_portfolio", "get_ticker", "get_candles", "place_paper_order"} <= set(names)
    assert tracker.requests == 4 and tracker.usage.total_tokens > 0
    assert snap["events"][-1]["kind"] == "final"


def test_no_order_is_placed_unless_the_task_asks_for_one():
    market = SimulatedMarket()
    status, *_ = run_agent(MockProvider(), build_demo_registry(market), task="Summarise the biggest mover")
    assert status == "completed" and market.orders == []


def test_tool_calls_in_one_turn_run_in_parallel():
    registry = ToolRegistry()
    for name in ("a", "b", "c"):
        registry.register(Tool(name, "x", {"type": "object"}, lambda args: time.sleep(0.4) or {"ok": True}))
    provider = ScriptedProvider([reply("go", [tool_use("a"), tool_use("b"), tool_use("c")]), reply("done")])
    started = time.monotonic()
    status, *_ = run_agent(provider, registry)
    assert status == "completed"
    assert time.monotonic() - started < 1.0  # sequential execution would take 1.2s


def test_results_are_returned_in_call_order_with_matching_ids():
    calls = [tool_use("echo", {"message": "one"}), tool_use("echo", {"message": "two"})]
    provider = ScriptedProvider([reply("go", calls), reply("done")])
    run_agent(provider, make_registry())
    results = provider.seen_messages[1][-1]["content"]
    assert [r["tool_use_id"] for r in results] == [c["id"] for c in calls]
    assert "one" in results[0]["content"] and "two" in results[1]["content"]


def test_iteration_limit_stops_a_runaway_agent():
    provider = LoopingProvider()
    status, reason, state, _ = run_agent(provider, limits=AgentLimits(max_iterations=3))
    assert status == "limit_reached" and "iteration limit" in reason
    assert provider.calls == 3


def test_tool_call_limit():
    provider = LoopingProvider()
    status, reason, *_ = run_agent(provider, limits=AgentLimits(max_iterations=50, max_tool_calls=4))
    assert status == "limit_reached" and "tool call limit" in reason
    assert provider.calls == 5  # the 5th request asks for a call that would exceed the limit


def test_token_budget_limit():
    provider = LoopingProvider(usage=Usage(input_tokens=600, output_tokens=0))
    status, reason, *_ = run_agent(provider, limits=AgentLimits(max_iterations=50, max_total_tokens=1000))
    assert status == "limit_reached" and "token budget" in reason


def test_runtime_limit():
    registry = ToolRegistry()
    registry.register(Tool("nap", "x", {"type": "object"}, lambda a: time.sleep(0.3) or {}))
    status, reason, *_ = run_agent(LoopingProvider("nap"), registry, limits=AgentLimits(max_iterations=100, max_runtime_seconds=0.8))
    assert status == "limit_reached" and "runtime limit" in reason


def test_cancellation_stops_the_run_promptly_even_in_a_slow_tool():
    registry = ToolRegistry()
    registry.register(Tool("slow", "x", {"type": "object"}, lambda a: time.sleep(5)))
    started = time.monotonic()
    status, reason, *_ = run_agent(LoopingProvider("slow"), registry, cancel_after=0.4)
    assert status == "cancelled"
    assert time.monotonic() - started < 3


def test_cancellation_while_waiting_for_the_model():
    status, *_ = run_agent(MockProvider(delay=5), cancel_after=0.3)
    assert status == "cancelled"


def test_disallowed_permission_is_refused_even_when_the_model_asks_politely():
    provider = ScriptedProvider([reply("saving", [tool_use("write_note", {"text": "x"})]), reply("ok")])
    status, _, state, _ = run_agent(provider, allowed_permissions=("read",))
    assert status == "completed"
    results = [e for e in state.snapshot()["events"] if e["kind"] == "tool_result"]
    assert results[0]["ok"] is False and "permission denied" in results[0]["preview"]


def test_model_cannot_use_unknown_arguments_such_as_leverage():
    registry = build_demo_registry(SimulatedMarket())
    call = tool_use("place_paper_order", {"symbol": "ALFA", "side": "buy", "quantity": 1, "leverage": 20})
    provider = ScriptedProvider([reply("trading", [call]), reply("done")])
    _, _, state, _ = run_agent(provider, registry)
    result = [e for e in state.snapshot()["events"] if e["kind"] == "tool_result"][0]
    assert result["ok"] is False and "invalid arguments" in result["preview"]


def test_non_retryable_provider_error_fails_with_a_sanitised_message():
    class Failing:
        name = "failing"

        def complete(self, **kwargs):
            raise ProviderError("AuthenticationError: invalid key " + FAKE_KEY)

    status, reason, state, _ = run_agent(Failing())
    assert status == "failed"
    text = str(state.snapshot())
    assert FAKE_KEY not in text and "sk-ant-abcdef" not in text


def test_retryable_provider_error_is_retried_once():
    calls = {"n": 0}

    class Flaky:
        name = "flaky"

        def complete(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ProviderError("RateLimitError", retryable=True)
            return reply("fine")

    status, _, state, _ = run_agent(Flaky())
    assert status == "completed" and calls["n"] == 2 and "retry" in kinds(state)


def test_model_timeout_fails_cleanly():
    status, reason, *_ = run_agent(MockProvider(delay=5), limits=AgentLimits(llm_timeout_seconds=0.3))
    assert status == "failed" and "timed out" in reason


def test_unexpected_provider_exception_does_not_leak_details():
    class Broken:
        name = "broken"

        def complete(self, **kwargs):
            raise KeyError("/secret/path/to/file.py")

    status, reason, state, _ = run_agent(Broken())
    assert status == "failed" and reason == "internal error"
    assert "/secret/path" not in str(state.snapshot())


def test_context_is_pruned_when_the_budget_is_small():
    registry = make_registry()
    big = tool_use("echo", {"message": "x" * 50})
    steps = [reply("go", [tool_use("echo", {"message": "y" * 50})]) for _ in range(6)] + [reply("done")]
    status, _, state, _ = run_agent(ScriptedProvider(steps), registry, limits=AgentLimits(context_token_budget=60, max_iterations=10))
    assert status == "completed" and "context_pruned" in kinds(state)
    assert big  # silence unused warning


def test_usage_and_cost_are_tracked():
    usage = Usage(input_tokens=1_000_000, output_tokens=100_000, cache_read_tokens=500_000, cache_write_tokens=200_000)
    _, _, state, tracker = run_agent(ScriptedProvider([reply("done", usage=usage)]))
    # 3.0*1 + 15*0.1 + 0.3*0.5 + 3.75*0.2 = 5.4
    assert tracker.cost == 5.4
    assert tracker.snapshot()["total_tokens"] == 1_800_000
