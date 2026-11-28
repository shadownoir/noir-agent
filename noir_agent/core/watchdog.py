"""Watchdog: detects a run that has stopped making progress and asks for it to be cancelled."""

from __future__ import annotations

import logging
import threading
from typing import Callable

from .state import RunState

logger = logging.getLogger("noir_agent.watchdog")


class Watchdog:
    """Cancels the active attempt when the run has been silent for ``stall_timeout`` seconds.

    Progress is any call to ``RunState.heartbeat()`` (iteration start, model reply, tool result, event).
    Recovery itself (retrying the task) is decided by the runner; the watchdog only detects and signals.
    """

    def __init__(
        self,
        state: RunState,
        on_stall: Callable[[float], None],
        *,
        stall_timeout: float = 45.0,
        check_interval: float = 1.0,
    ) -> None:
        self.state = state
        self.on_stall = on_stall
        self.stall_timeout = stall_timeout
        self.check_interval = check_interval
        self.stalls_detected = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._fired = False

    def reset(self) -> None:
        """Re-arm after a recovery attempt starts."""
        self._fired = False
        self.state.heartbeat()

    def check_once(self) -> bool:
        """Return True (and signal) when the run is currently stalled. Deterministic; used by tests."""
        if not self.state.running or self._fired:
            return False
        silent = self.state.seconds_since_heartbeat()
        if silent < self.stall_timeout:
            return False
        self._fired = True
        self.stalls_detected += 1
        logger.warning("run stalled: no progress for %.1fs", silent)
        self.state.event("watchdog", message=f"no progress for {silent:.0f}s; requesting recovery")
        try:
            self.on_stall(silent)
        except Exception:  # noqa: BLE001 - the watchdog must never die
            logger.exception("watchdog callback failed")
        return True

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="noir-watchdog", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.check_interval):
            self.check_once()
