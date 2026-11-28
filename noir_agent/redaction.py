"""Secret redaction for logs, events and error messages.

Redaction is a safety net: secrets should never be put into events or logs in the first place.
"""

from __future__ import annotations

import logging
import re

REDACTED = "[REDACTED]"

_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
    # key=value / key: value style assignments for sensitive names
    re.compile(
        r"(?i)\b([A-Za-z0-9_\-]*(?:api[_-]?key|secret|token|password|passwd|access[_-]?id)[A-Za-z0-9_\-]*)"
        r"(\s*[=:]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;}\"']+)"
    ),
    # long hex strings that look like exchange-style keys
    re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{32}|[0-9A-Fa-f]{48}|[0-9A-Fa-f]{64})(?![0-9A-Fa-f])"),
]


def redact(value: object) -> str:
    """Return ``value`` as text with anything that looks like a credential replaced."""
    text = value if isinstance(value, str) else str(value)
    for pattern in _PATTERNS:
        if pattern.groups >= 2:
            text = pattern.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
        else:
            text = pattern.sub(REDACTED, text)
    return text


class RedactingFilter(logging.Filter):
    """Logging filter that redacts the formatted message and string arguments."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003 - logging API name
        try:
            record.msg = redact(record.getMessage())
            record.args = ()
        except Exception:  # pragma: no cover - never break logging
            pass
        return True


def install_logging(level: int = logging.INFO, log_file: str | None = None) -> logging.Logger:
    """Configure the ``noir_agent`` logger with redaction. Safe to call more than once."""
    logger = logging.getLogger("noir_agent")
    if getattr(logger, "_noir_configured", False):
        return logger
    logger.setLevel(level)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(RedactingFilter())
        logger.addHandler(handler)
    logger.propagate = False
    logger._noir_configured = True  # type: ignore[attr-defined]
    return logger
