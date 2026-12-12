"""OllamaProvider tests with a fake HTTP transport (no real Ollama needed)."""

import asyncio
import json

import httpx2 as httpx
import pytest

from app.ai.ollama import OllamaProvider
from app.ai.provider import AIProviderError, AIUnavailableError, ChatMessage

MESSAGES = [ChatMessage("system", "be nice"), ChatMessage("user", "hi")]


def make_provider(handler) -> OllamaProvider:
    return OllamaProvider(
        base_url="http://ollama.test", model="qwen3:1.7b", transport=httpx.MockTransport(handler)
    )


def ndjson(*objects) -> bytes:
    return b"".join(json.dumps(o).encode() + b"\n" for o in objects)


def collect(provider: OllamaProvider) -> list[str]:
    async def run() -> list[str]:
        try:
            return [chunk async for chunk in provider.stream_chat(MESSAGES)]
        finally:
            await provider.aclose()

    return asyncio.run(run())


def test_streams_chunks_and_sends_expected_payload() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            content=ndjson(
                {"message": {"role": "assistant", "content": "Hel"}, "done": False},
                {"message": {"role": "assistant", "content": "lo!"}, "done": False},
                {"message": {"role": "assistant", "content": ""}, "done": True},
            ),
        )

    assert collect(make_provider(handler)) == ["Hel", "lo!"]
    assert seen["path"] == "/api/chat"
    assert seen["body"]["model"] == "qwen3:1.7b"
    assert seen["body"]["stream"] is True
    assert seen["body"]["think"] is False
    assert seen["body"]["options"]["num_ctx"] == 4096
    assert seen["body"]["messages"] == [
        {"role": "system", "content": "be nice"},
        {"role": "user", "content": "hi"},
    ]


def test_connection_error_becomes_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(AIUnavailableError, match="Ollama"):
        collect(make_provider(handler))


def test_missing_model_gives_helpful_message() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'qwen3:1.7b' not found"})

    with pytest.raises(AIProviderError, match="ollama pull qwen3:1.7b"):
        collect(make_provider(handler))


def test_error_inside_stream_is_raised() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=ndjson({"error": "out of memory"}))

    with pytest.raises(AIProviderError, match="out of memory"):
        collect(make_provider(handler))


def test_status_reports_installed_model() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen3:1.7b"}, {"name": "llama3.2:latest"}]})

    async def run():
        provider = make_provider(handler)
        try:
            return await provider.status()
        finally:
            await provider.aclose()

    status = asyncio.run(run())
    assert status.available and status.model_installed
    assert status.installed_models == ["llama3.2:latest", "qwen3:1.7b"]


def test_status_when_ollama_is_down() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    async def run():
        provider = make_provider(handler)
        try:
            return await provider.status()
        finally:
            await provider.aclose()

    status = asyncio.run(run())
    assert not status.available
    assert status.error == "Ollama is not reachable"
