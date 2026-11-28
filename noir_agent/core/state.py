"""Thread-safe run state shared by the agent, the watchdog and the web layer."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from ..redaction import redact

STATUSES = {"idle", "running", "completed", "failed", "cancelled", "stalled", "limit_reached"}
TERMINAL = STATUSES - {"idle", "running"}

MAX_EVENTS = 400
MAX_TEXT = 2000


def _clean(value: Any) -> Any:
    """Redact and truncate everything that ends up in an event."""
    if isinstance(value, str):
        text = redact(value)
        return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "..."
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in list(value.items())[:50]}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in list(value)[:50]]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return _clean(str(value))


class RunState:
    """Everything the UI needs to show about the current (or last) run."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._reset()

    def _reset(self) -> None:
        self.run_id = ""
        self.status = "idle"
        self.task = ""
        self.iteration = 0
        self.max_iterations = 0
        self.error = ""
        self.stop_reason = ""
        self.started_at: str | None = None
        self.ended_at: str | None = None
        self.usage: dict[str, Any] = {}
        self._events: list[dict[str, Any]] = []
        self._seq = 0
        self._heartbeat = time.monotonic()

    # ---- lifecycle -------------------------------------------------------------------------
    def begin(self, task: str, max_iterations: int) -> str:
        with self._lock:
            self._reset()
            self.run_id = uuid.uuid4().hex[:12]
            self.status = "running"
            self.task = _clean(task)
            self.max_iterations = max_iterations
            self.started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.heartbeat()
            self.event("start", task=task)
            return self.run_id

    def finish(self, status: str, error: str = "", reason: str = "") -> None:
        if status not in TERMINAL:
            raise ValueError(f"not a terminal status: {status}")
        with self._lock:
            self.status = status
            self.error = _clean(error) if error else ""
            self.stop_reason = _clean(reason) if reason else ""
            self.ended_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.event("end", status=status, reason=reason, error=error)

    @property
    def running(self) -> bool:
        with self._lock:
            return self.status == "running"

    # ---- progress ----------------------------------------------------------------------------
    def heartbeat(self) -> None:
        with self._lock:
            self._heartbeat = time.monotonic()

    def seconds_since_heartbeat(self) -> float:
        with self._lock:
            return time.monotonic() - self._heartbeat

    def set_iteration(self, iteration: int) -> None:
        with self._lock:
            self.iteration = iteration
            self.heartbeat()

    def set_usage(self, usage: dict[str, Any]) -> None:
        with self._lock:
            self.usage = dict(usage)

    def event(self, kind: str, **data: Any) -> None:
        with self._lock:
            self._seq += 1
            entry = {"seq": self._seq, "time": datetime.now(timezone.utc).strftime("%H:%M:%S"), "kind": kind}
            entry.update(_clean(data))
            self._events.append(entry)
            if len(self._events) > MAX_EVENTS:
                del self._events[: len(self._events) - MAX_EVENTS]
            self.heartbeat()

    def snapshot(self, since: int = 0) -> dict[str, Any]:
        with self._lock:
            return {
                "run_id": self.run_id,
                "status": self.status,
                "task": self.task,
                "iteration": self.iteration,
                "max_iterations": self.max_iterations,
                "error": self.error,
                "stop_reason": self.stop_reason,
                "started_at": self.started_at,
                "ended_at": self.ended_at,
                "usage": dict(self.usage),
                "events": [dict(e) for e in self._events if e["seq"] > since],
                "last_seq": self._seq,
            }
