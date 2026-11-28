from types import SimpleNamespace

import pytest

from noir_agent.config import Settings
from noir_agent.core.tools import wrap_untrusted
from noir_agent.providers.anthropic_provider import AnthropicProvider
from noir_agent.providers.base import ProviderError
from noir_agent.providers.mock import MockProvider, parse_tool_json
from noir_agent.providers.registry import create_provider


class FakeMessages:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.last_request = response, error, None

    def create(self, **request):
        self.last_request = request
        if self.error:
            raise self.error
        return self.response


def fake_client(response=None, error=None):
    return SimpleNamespace(messages=FakeMessages(response, error))


def sample_response():
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text="hello"), SimpleNamespace(type="tool_use", id="tu_1", name="ping", input={"a": 1})],
        stop_reason="tool_use",
        usage=SimpleNamespace(input_tokens=11, output_tokens=7, cache_read_input_tokens=5, cache_creation_input_tokens=3),
        model="fake-model",
    )


def test_anthropic_provider_sets_cache_breakpoints_and_maps_the_response():
    client = fake_client(sample_response())
    provider = AnthropicProvider(client)
    tools = [{"name": "a", "description": "x", "input_schema": {"type": "object"}}, {"name": "b", "description": "y", "input_schema": {"type": "object"}}]
    response = provider.complete(system="be brief", messages=[{"role": "user", "content": [{"type": "text", "text": "hi"}]}], tools=tools, max_tokens=100, model="m")

    request = client.messages.last_request
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in request["tools"][0] and request["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in tools[-1]  # the caller's definitions are not modified
    assert response.text == "hello" and response.tool_calls == [{"type": "tool_use", "id": "tu_1", "name": "ping", "input": {"a": 1}}]
    assert (response.usage.input_tokens, response.usage.output_tokens, response.usage.cache_read_tokens, response.usage.cache_write_tokens) == (11, 7, 5, 3)
    assert response.model == "fake-model"


def test_anthropic_provider_without_tools_omits_the_tools_field():
    client = fake_client(sample_response())
    AnthropicProvider(client).complete(system="s", messages=[], tools=[], max_tokens=10, model="m")
    assert "tools" not in client.messages.last_request


class RateLimitError(Exception):
    pass


def test_anthropic_errors_are_classified_and_redacted():
    fake_key = "sk-" + "ant-" + "FAKE" * 7
    provider = AnthropicProvider(fake_client(error=RateLimitError(f"slow down {fake_key}")))
    with pytest.raises(ProviderError) as info:
        provider.complete(system="s", messages=[], tools=[], max_tokens=10, model="m")
    assert info.value.retryable is True and fake_key not in str(info.value)

    other = AnthropicProvider(fake_client(error=ValueError("bad request")))
    with pytest.raises(ProviderError) as info:
        other.complete(system="s", messages=[], tools=[], max_tokens=10, model="m")
    assert info.value.retryable is False


def test_anthropic_provider_needs_a_key_from_the_environment(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    pytest.importorskip("anthropic")
    with pytest.raises(ProviderError, match="ANTHROPIC_API_KEY"):
        AnthropicProvider()


def test_registry_selects_providers_and_rejects_unknown_names():
    assert create_provider("mock", Settings()).name == "mock"
    with pytest.raises(ValueError, match="unknown provider"):
        create_provider("exchange-bot", Settings())


def test_mock_provider_is_deterministic_and_reports_usage():
    messages = [{"role": "user", "content": [{"type": "text", "text": "hello"}]}]
    first = MockProvider().complete(system="s", messages=messages, tools=[], max_tokens=10, model="")
    second = MockProvider().complete(system="s", messages=messages, tools=[], max_tokens=10, model="")
    assert first.blocks == second.blocks
    assert [c["name"] for c in first.tool_calls] == ["list_markets", "get_portfolio"]
    assert first.usage.total_tokens > 0


def test_parse_tool_json_handles_wrapped_and_invalid_payloads():
    assert parse_tool_json(wrap_untrusted("t", '{"a": 1}')) == {"a": 1}
    assert parse_tool_json(wrap_untrusted("t", "not json")) is None
