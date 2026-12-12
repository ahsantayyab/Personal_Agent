"""Cloud (OpenAI-compatible) provider, fallback to the local model, and API-key redaction."""

import asyncio
import json
import logging

import httpx2 as httpx
import pytest

from app.ai.cloud import CloudProvider, FallbackProvider
from app.ai.fake import FakeProvider
from app.ai.provider import AIProviderError, ChatMessage
from app.core.logging import RedactSecretsFilter

KEY = "gsk_testkey1234567890abcdef"


def make(handler) -> CloudProvider:
    return CloudProvider(
        base_url="https://api.groq.com/openai/v1", api_key=KEY, model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(handler),
    )


def run(coro):
    return asyncio.run(coro)


def test_streams_content_and_sends_key() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        chunks = [
            {"choices": [{"delta": {"reasoning": "thinking..."}}]},
            {"choices": [{"delta": {"content": "Assalam "}}]},
            {"choices": [{"delta": {"content": "o alaikum!"}}]},
        ]
        body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    provider = make(handler)
    reply = run(provider.chat([ChatMessage("user", "salam")]))

    assert reply == "Assalam o alaikum!"  # reasoning text is never shown
    assert seen["auth"] == f"Bearer {KEY}"
    assert seen["body"]["stream"] is True
    assert seen["body"]["reasoning_effort"] == "low"


def test_complete_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["response_format"] == {"type": "json_object"}
        assert "JSON schema" in body["messages"][0]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"intent": "chat"}'}}]})

    assert run(make(handler).complete_json([ChatMessage("user", "hi")], {"type": "object"})) == {"intent": "chat"}


def test_bad_key_gives_clear_error() -> None:
    provider = make(lambda request: httpx.Response(401, json={"error": {"message": "invalid"}}))
    with pytest.raises(AIProviderError, match="API key"):
        run(provider.chat([ChatMessage("user", "hi")]))


def test_fallback_to_local_when_cloud_fails() -> None:
    cloud = make(lambda request: httpx.Response(429, json={}))
    local = FakeProvider(reply="local answer")
    provider = FallbackProvider(cloud, local)

    assert run(provider.chat([ChatMessage("user", "hi")])) == "local answer"
    assert provider.last_used is local


def test_status_reports_local_when_cloud_down() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    provider = FallbackProvider(make(handler), FakeProvider())
    status = run(provider.status())
    assert status.available is True
    assert status.model == "fake-model"
    assert "Cloud model unavailable" in (status.error or "")


def test_api_keys_are_redacted_from_logs() -> None:
    record = logging.LogRecord("alexa", logging.INFO, __file__, 1, "calling with %s", (f"Bearer {KEY}",), None)
    RedactSecretsFilter().filter(record)
    assert KEY not in record.getMessage()
    record = logging.LogRecord("alexa", logging.INFO, __file__, 1, f"key is {KEY}", None, None)
    RedactSecretsFilter().filter(record)
    assert KEY not in record.getMessage()


def test_rate_limit_cooldown_skips_requests_until_reset() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, json={}, headers={"retry-after": "30"})

    provider = make(handler)
    for _ in range(3):
        with pytest.raises(AIProviderError, match="limit"):
            run(provider.complete_json([ChatMessage("user", "hi")], {"type": "object"}))
    assert len(calls) == 1  # no more requests while Groq said "wait 30 s"


def test_busy_big_model_uses_small_cloud_model_before_local() -> None:
    big = make(lambda request: httpx.Response(429, json={}))

    def small_handler(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["model"] == "openai/gpt-oss-20b"
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"intent": "chat"}'}}]})

    small = CloudProvider(
        base_url="https://api.groq.com/openai/v1", api_key=KEY, model="openai/gpt-oss-20b",
        transport=httpx.MockTransport(small_handler),
    )
    local = FakeProvider(json_reply={"intent": "local"})
    provider = FallbackProvider(FallbackProvider(big, small), local)

    assert run(provider.complete_json([ChatMessage("user", "hi")], {})) == {"intent": "chat"}
    assert provider.answered_by is small
    assert provider.smart  # still a cloud model
    assert local.json_calls == []


def test_registry_builds_backup_chain() -> None:
    from app.ai.registry import create_provider
    from app.core.config import Settings

    settings = Settings(_env_file=None, cloud_api_key="gsk_x", ai_provider="auto")
    provider = create_provider(settings)
    assert isinstance(provider, FallbackProvider) and isinstance(provider.primary, FallbackProvider)
    assert provider.primary.fallback.model == "openai/gpt-oss-20b"
    none = create_provider(Settings(_env_file=None, cloud_api_key="gsk_x", cloud_backup_model=""))
    assert isinstance(none.primary, CloudProvider)
