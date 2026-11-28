"""Runtime configuration, read from environment variables (optionally a local ``.env`` file)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    try:
        return float(raw) if raw else default
    except ValueError:
        return default


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    """All tunables. Defaults are conservative and local-only."""

    # --- server ---
    host: str = "127.0.0.1"
    port: int = 5050
    debug: bool = False
    token: str = ""  # access token for the web UI/API; generated at startup when empty
    secret_key: str = ""  # Flask session signing key; random per process when empty
    secure_cookies: bool = False  # set true when served over HTTPS
    allowed_hosts: tuple[str, ...] = ()  # extra accepted Host header values
    trust_proxy: int = 0

    # --- provider ---
    provider: str = "mock"
    model: str = "claude-sonnet-4-5-20250929"

    # --- agent limits (enforced in code) ---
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

    # --- watchdog ---
    stall_timeout_seconds: float = 45.0
    max_recoveries: int = 1

    # --- web ---
    max_task_chars: int = 1000
    max_request_bytes: int = 16 * 1024

    extra: dict = field(default_factory=dict)

    @property
    def is_loopback(self) -> bool:
        return self.host in LOOPBACK_HOSTS


def load_dotenv_if_available() -> None:
    """Load ``.env`` from the working directory when python-dotenv is installed (it never overrides real env vars)."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - optional dependency
        return
    load_dotenv(override=False)


def load_settings() -> Settings:
    """Build :class:`Settings` from ``NOIR_*`` environment variables."""
    load_dotenv_if_available()
    extra_hosts = tuple(h.strip() for h in os.environ.get("NOIR_ALLOWED_HOSTS", "").split(",") if h.strip())
    return Settings(
        host=os.environ.get("NOIR_HOST", "127.0.0.1").strip() or "127.0.0.1",
        port=_int("NOIR_PORT", 5050),
        debug=_bool("NOIR_DEBUG", False),
        token=os.environ.get("NOIR_TOKEN", "").strip(),
        secret_key=os.environ.get("NOIR_SECRET_KEY", "").strip(),
        secure_cookies=_bool("NOIR_SECURE_COOKIES", False),
        allowed_hosts=extra_hosts,
        trust_proxy=_int("NOIR_TRUST_PROXY", 0),
        provider=os.environ.get("NOIR_PROVIDER", "mock").strip().lower() or "mock",
        model=os.environ.get("NOIR_MODEL", "claude-sonnet-4-5-20250929").strip() or "claude-sonnet-4-5-20250929",
        max_iterations=_int("NOIR_MAX_ITERATIONS", 8),
        max_tool_calls=_int("NOIR_MAX_TOOL_CALLS", 40),
        max_runtime_seconds=_float("NOIR_MAX_RUNTIME_SECONDS", 120.0),
        tool_timeout_seconds=_float("NOIR_TOOL_TIMEOUT_SECONDS", 10.0),
        llm_timeout_seconds=_float("NOIR_LLM_TIMEOUT_SECONDS", 60.0),
        max_total_tokens=_int("NOIR_MAX_TOTAL_TOKENS", 200_000),
        stall_timeout_seconds=_float("NOIR_STALL_TIMEOUT_SECONDS", 45.0),
        max_recoveries=_int("NOIR_MAX_RECOVERIES", 1),
    )
