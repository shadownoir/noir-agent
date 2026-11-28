"""Small web-security helpers: rate limiting, CSRF, constant-time comparison, input cleaning."""

from __future__ import annotations

import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class RateLimiter:
    """Sliding-window limiter keyed by client address. In memory and per process."""

    def __init__(self, max_events: int, window_seconds: float) -> None:
        self.max_events = max_events
        self.window = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._events[key]
        while q and now - q[0] > self.window:
            q.popleft()
        return q

    def blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.monotonic())) >= self.max_events

    def hit(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._prune(key, now).append(now)

    def check_and_hit(self, key: str) -> bool:
        """Record an event; return False when the key is over its limit (the event is not recorded)."""
        with self._lock:
            now = time.monotonic()
            q = self._prune(key, now)
            if len(q) >= self.max_events:
                return False
            q.append(now)
            return True

    def retry_after(self, key: str) -> int:
        with self._lock:
            q = self._prune(key, time.monotonic())
            return max(1, int(self.window - (time.monotonic() - q[0]))) if q else 1


def safe_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def clean_task(raw: object, max_chars: int) -> str | None:
    """Validate and normalise a user task. Returns None when it is invalid."""
    if not isinstance(raw, str):
        return None
    text = _CONTROL.sub("", raw).strip()
    if not text or len(text) > max_chars:
        return None
    return text
