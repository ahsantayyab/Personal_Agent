"""Ollama implementation of `AIProvider` (https://github.com/ollama/ollama/blob/main/docs/api.md)."""

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx2 as httpx

from app.ai.provider import (
    AIProvider,
    AIProviderError,
    AIUnavailableError,
    ChatMessage,
    ProviderStatus,
)

logger = logging.getLogger("alexa.ai")


class OllamaProvider(AIProvider):
    name = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        context_tokens: int = 4096,
        temperature: float = 0.6,
        timeout_seconds: float = 180,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self._options = {"num_ctx": context_tokens, "temperature": temperature}
        # `read` timeout = max gap between chunks; the first chunk includes model load time.
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=5.0),
            transport=transport,
        )

    async def stream_chat(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            # Qwen3-style "thinking" is slow on CPU and not needed for conversation.
            "think": False,
            "options": self._options,
        }
        try:
            async with self._client.stream("POST", "/api/chat", json=payload) as response:
                if response.status_code != 200:
                    await response.aread()
                    raise AIProviderError(self._describe_http_error(response))

                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise AIProviderError(f"The model reported an error: {data['error']}")
                    chunk = data.get("message", {}).get("content", "")
                    if chunk:
                        yield chunk
                    if data.get("done"):
                        return
        except httpx.ConnectError as exc:
            raise AIUnavailableError(
                "Can't reach Ollama. Make sure the Ollama app is running."
            ) from exc
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                "The model took too long to respond. The computer may be low on memory."
            ) from exc
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            logger.warning("Ollama request failed: %s", type(exc).__name__)
            raise AIProviderError("Lost connection to the model while it was replying.") from exc

    async def complete_json(
        self, messages: list[ChatMessage], schema: dict[str, Any]
    ) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "think": False,
            "format": schema,
            "options": {**self._options, "temperature": 0},
        }
        try:
            response = await self._client.post("/api/chat", json=payload)
        except httpx.ConnectError as exc:
            raise AIUnavailableError("Can't reach Ollama.") from exc
        except httpx.HTTPError as exc:
            raise AIProviderError("The model did not respond.") from exc
        if response.status_code != 200:
            raise AIProviderError(self._describe_http_error(response))
        try:
            data = json.loads(response.json()["message"]["content"])
        except (ValueError, KeyError, TypeError) as exc:
            raise AIProviderError("The model returned invalid JSON.") from exc
        if not isinstance(data, dict):
            raise AIProviderError("The model returned invalid JSON.")
        return data

    async def status(self) -> ProviderStatus:
        try:
            response = await self._client.get("/api/tags", timeout=5.0)
            response.raise_for_status()
            installed = sorted(m["name"] for m in response.json().get("models", []))
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            return ProviderStatus(
                provider=self.name,
                model=self.model,
                available=False,
                model_installed=False,
                error="Ollama is not reachable" if isinstance(exc, httpx.ConnectError) else str(exc),
            )
        return ProviderStatus(
            provider=self.name,
            model=self.model,
            available=True,
            model_installed=self._normalize(self.model) in {self._normalize(n) for n in installed},
            installed_models=installed,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _describe_http_error(self, response: httpx.Response) -> str:
        try:
            detail = response.json().get("error", "")
        except ValueError:
            detail = ""
        if response.status_code == 404:
            return f"The model '{self.model}' is not installed. Run: ollama pull {self.model}"
        return f"Ollama returned an error ({response.status_code}). {detail}".strip()

    @staticmethod
    def _normalize(name: str) -> str:
        return name if ":" in name else f"{name}:latest"
