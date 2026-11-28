import time

from noir_agent.core.agent import Agent, AgentLimits
from noir_agent.core.runner import AgentRunner, RunnerBusy
from noir_agent.core.state import RunState
from noir_agent.core.watchdog import Watchdog
from noir_agent.demo.market import SimulatedMarket
from noir_agent.demo.tools import build_demo_registry
from noir_agent.providers.mock import MockProvider
from helpers import LoopingProvider, make_registry

import pytest

PRICING = {"input": 0.0, "output": 0.0, "cache_read": 0.0, "cache_write": 0.0}


def runner_for(provider, *, stall=0.4, recoveries=1, limits=None, registry=None):
    agent = Agent(provider, registry or build_demo_registry(SimulatedMarket()), "system", limits or AgentLimits(llm_timeout_seconds=30), model="m")
    return AgentRunner(agent, PRICING, stall_timeout=stall, max_recoveries=recoveries, watchdog_interval=0.05)


def wait_done(runner, seconds=10):
    assert runner.wait(seconds), "run did not finish in time"


def test_watchdog_detects_a_stalled_run_deterministically():
    state = RunState()
    state.begin("task", 5)
    signals = []
    dog = Watchdog(state, signals.append, stall_timeout=0.05, check_interval=1)
    assert dog.check_once() is False  # just started
    time.sleep(0.1)
    assert dog.check_once() is True and len(signals) == 1
    assert dog.check_once() is False  # fires once until re-armed
    dog.reset()
    time.sleep(0.1)
    assert dog.check_once() is True and dog.stalls_detected == 2
    assert any(e["kind"] == "watchdog" for e in state.snapshot()["events"])


def test_watchdog_ignores_finished_runs():
    state = RunState()
    state.begin("task", 5)
    state.finish("completed")
    dog = Watchdog(state, lambda s: None, stall_timeout=0.0)
    assert dog.check_once() is False


def test_runner_recovers_from_a_hung_model_call():
    runner = runner_for(MockProvider(hang_first_calls=1), stall=0.4, recoveries=1)
    runner.start("Scan the market")
    wait_done(runner)
    snap = runner.state.snapshot()
    kinds = [e["kind"] for e in snap["events"]]
    assert snap["status"] == "completed", snap
    assert "watchdog" in kinds and "recovery" in kinds
    runner.shutdown()


def test_runner_gives_up_after_the_recovery_budget_is_spent():
    runner = runner_for(MockProvider(hang_first_calls=99), stall=0.3, recoveries=1)
    runner.start("Scan the market")
    wait_done(runner)
    assert runner.state.snapshot()["status"] == "stalled"
    runner.shutdown()


def test_runner_rejects_a_second_concurrent_run():
    runner = runner_for(MockProvider(delay=1.0), stall=30)
    runner.start("first")
    with pytest.raises(RunnerBusy):
        runner.start("second")
    runner.cancel()
    wait_done(runner)
    runner.start("third")  # allowed again once the previous run ended
    runner.cancel()
    wait_done(runner)
    runner.shutdown()


def test_cancel_returns_false_when_idle_and_ends_a_running_task():
    runner = runner_for(LoopingProvider(), registry=make_registry(), limits=AgentLimits(max_iterations=10_000, max_tool_calls=10_000, max_runtime_seconds=60))
    assert runner.cancel() is False
    runner.start("loop forever")
    time.sleep(0.2)
    assert runner.cancel() is True
    wait_done(runner)
    assert runner.state.snapshot()["status"] == "cancelled"
    runner.shutdown()


def test_shutdown_cancels_the_active_run_and_blocks_new_ones():
    runner = runner_for(MockProvider(delay=5), stall=30)
    runner.start("slow")
    started = time.monotonic()
    runner.shutdown(timeout=3)
    assert time.monotonic() - started < 3.5
    assert not runner.state.running
    with pytest.raises(RuntimeError):
        runner.start("after shutdown")
