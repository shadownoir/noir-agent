"""Runs one agent task in the background with a watchdog, cancellation and safe shutdown."""

from __future__ import annotations

import logging
import threading

from .agent import Agent, CancelToken
from .state import RunState
from .usage import UsageTracker
from .watchdog import Watchdog

logger = logging.getLogger("noir_agent.runner")


class RunnerBusy(Exception):
    """A run is already in progress."""


class AgentRunner:
    """Owns the current run. At most one run is active at a time."""

    def __init__(
        self,
        agent: Agent,
        pricing: dict[str, float],
        *,
        stall_timeout: float = 45.0,
        max_recoveries: int = 1,
        watchdog_interval: float = 1.0,
        state: RunState | None = None,
    ) -> None:
        self.agent = agent
        self.pricing = pricing
        self.state = state or RunState()
        self.max_recoveries = max_recoveries
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._token = CancelToken()
        self._watchdog = Watchdog(
            self.state,
            self._on_stall,
            stall_timeout=stall_timeout,
            check_interval=watchdog_interval,
        )
        self._closed = False

    # ---- control ------------------------------------------------------------------------------
    def start(self, task: str) -> str:
        with self._lock:
            if self._closed:
                raise RuntimeError("runner is shut down")
            if self.state.running:
                raise RunnerBusy("a run is already in progress")
            run_id = self.state.begin(task, self.agent.limits.max_iterations)
            self._token = CancelToken()
            self._thread = threading.Thread(target=self._run, args=(task,), name="noir-run", daemon=True)
            self._watchdog.reset()
            self._watchdog.start()
            self._thread.start()
            return run_id

    def cancel(self, reason: str = "user") -> bool:
        """Request cancellation of the active run. Returns False when nothing is running."""
        with self._lock:
            if not self.state.running:
                return False
            self._token.cancel(reason)
            self.state.event("cancel_requested", reason=reason)
            return True

    def wait(self, timeout: float | None = None) -> bool:
        """Block until the active run ends. Returns True when no run is active afterwards."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return not self.state.running

    def shutdown(self, timeout: float = 3.0) -> None:
        """Cancel any active run, stop the watchdog and wait briefly for the worker to finish."""
        with self._lock:
            self._closed = True
            if self.state.running:
                self._token.cancel("shutdown")
        self._watchdog.stop()
        self.wait(timeout)

    # ---- internals ----------------------------------------------------------------------------
    def _on_stall(self, silent_for: float) -> None:
        self._token.cancel("watchdog")

    def _run(self, task: str) -> None:
        tracker = UsageTracker(self.pricing)
        status, reason = "failed", "internal error"
        try:
            attempt = 0
            while True:
                attempt += 1
                status, reason = self.agent.run(task, self.state, self._token, tracker)
                if status == "stalled" and attempt <= self.max_recoveries and not self._closed:
                    self.state.event("recovery", attempt=attempt, message="restarting the task after a stall")
                    self._token = CancelToken()
                    self._watchdog.reset()
                    continue
                break
        except Exception:  # noqa: BLE001
            logger.exception("runner crashed")
        finally:
            self.state.set_usage(tracker.snapshot())
            self.state.finish(status, reason=reason)
