"""Run a callable with a timeout and cooperative cancellation, without blocking forever."""

from __future__ import annotations

import threading
from typing import Any, Callable


class CallTimeout(Exception):
    """The call did not finish before its timeout."""


class CallCancelled(Exception):
    """The call was abandoned because the run was cancelled."""


def call_with_timeout(
    fn: Callable[[], Any],
    timeout: float | None,
    cancel_event: threading.Event | None = None,
    poll_interval: float = 0.05,
) -> Any:
    """Run ``fn`` in a daemon thread and wait for it.

    Raises :class:`CallTimeout` after ``timeout`` seconds or :class:`CallCancelled` as soon as
    ``cancel_event`` is set. A call that is abandoned keeps running in its daemon thread (Python
    cannot kill threads), but its result is discarded and it can never block shutdown.
    """
    done = threading.Event()
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001 - re-raised in the caller
            box["error"] = exc
        finally:
            done.set()

    thread = threading.Thread(target=target, name="noir-call", daemon=True)
    thread.start()

    waited = 0.0
    while not done.wait(poll_interval):
        waited += poll_interval
        if cancel_event is not None and cancel_event.is_set():
            raise CallCancelled()
        if timeout is not None and waited >= timeout:
            raise CallTimeout(f"timed out after {timeout:g}s")

    if "error" in box:
        raise box["error"]
    return box.get("value")
