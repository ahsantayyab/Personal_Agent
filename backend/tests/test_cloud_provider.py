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
    record = logging.LogRecord("aura", logging.INFO, __file__, 1, "calling with %s", (f"Bearer {KEY}",), None)
    RedactSecretsFilter().filter(record)
    assert KEY not in record.getMessage()
    record = logging.LogRecord("aura", logging.INFO, __file__, 1, f"key is {KEY}", None, None)
    RedactSecretsFilter().filter(record)
    assert KEY not in record.getMessage()
