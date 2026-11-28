import logging

import pytest

from noir_agent.core.state import RunState
from noir_agent.redaction import REDACTED, RedactingFilter, redact

# Obviously fake values assembled at runtime so that no scanner treats this file as containing a secret.
FAKE_ANTHROPIC = "sk-" + "ant-" + "FAKE" * 7
FAKE_GITHUB = "gh" + "p_" + "FAKE" * 8
FAKE_HEX = "0123456789abcdef" * 2  # pragma: allowlist secret


@pytest.mark.parametrize(
    "text",
    [
        f"key is {FAKE_ANTHROPIC}",
        f"token {FAKE_GITHUB}",
        "Authorization: Bearer " + "FAKE" * 8,
        f"API_KEY={FAKE_HEX}",
        'password: "hunter2hunter2"',  # pragma: allowlist secret
        f"exchange access id {FAKE_HEX}",
        "AKIA" + "ABCDEFGHIJKLMNOP",
        "-----BEGIN " + "PRIVATE KEY-----\nMIIB\n-----END " + "PRIVATE KEY-----",
    ],
    ids=["anthropic", "github", "bearer", "api-key-assignment", "password", "hex-id", "aws", "pem"],
)
def test_secrets_are_redacted(text):
    cleaned = redact(text)
    assert REDACTED in cleaned
    for secret in (FAKE_ANTHROPIC, FAKE_GITHUB, FAKE_HEX, "hunter2hunter2", "MIIB"):
        assert secret not in cleaned


def test_ordinary_text_is_untouched():
    text = "Scanning 5 simulated assets; DLTA moved +9.49% in 24 hours."
    assert redact(text) == text


def test_key_names_are_kept_but_values_removed():
    assert redact("NOIR_TOKEN=abc123def456") == f"NOIR_TOKEN={REDACTED}"


def test_logging_filter_redacts_messages_and_arguments(caplog):
    logger = logging.getLogger("noir_agent.redaction_test")
    logger.setLevel(logging.INFO)
    logger.addFilter(RedactingFilter())
    with caplog.at_level(logging.INFO, logger="noir_agent.redaction_test"):
        logger.info("calling with %s", FAKE_ANTHROPIC)
    assert FAKE_ANTHROPIC not in caplog.text and REDACTED in caplog.text


def test_run_state_events_are_redacted_and_truncated():
    state = RunState()
    state.begin(f"my key is {FAKE_ANTHROPIC}", 3)
    state.event("tool_result", preview=f"leaked {FAKE_HEX}", nested={"secret": f"token={FAKE_GITHUB}"})
    state.event("assistant", text="x" * 10_000)
    dump = str(state.snapshot())
    assert FAKE_ANTHROPIC not in dump and FAKE_HEX not in dump and FAKE_GITHUB not in dump
    assert max(len(e.get("text", "")) for e in state.snapshot()["events"]) < 2100
