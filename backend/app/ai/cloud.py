"""Cloud model through an OpenAI-compatible API (default: Groq).

Works with any service that speaks the OpenAI `chat/completions` format
(Groq, OpenRouter, Google Gemini's compatibility endpoint, ...).
The API key comes from `.env` and is never logged.
"""

import json
import logging
import time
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


class CloudProvider(AIProvider):
    name = "cloud"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.6,
        timeout_seconds: float = 60,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.name = "groq" if "groq.com" in base_url else "cloud"
        self._temperature = temperature
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(timeout_seconds, connect=5.0),
            transport=transport,
        )
        self._status_cache: tuple[float, ProviderStatus] | None = None
        self._cooldown_until = 0.0  # after a 429: don't call again until the limit resets

    def _check_cooldown(self) -> None:
        if time.monotonic() < self._cooldown_until:
            raise AIProviderError("Cloud model limit reached for now.")

    def _payload(self, messages: list[ChatMessage], **extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": self._temperature,
            **extra,
        }
        if "gpt-oss" in self.model:
            # Reasoning models: keep thinking short so replies start fast.
            payload["reasoning_effort"] = "low"
        return payload

    async def stream_chat(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        self._check_cooldown()
        try:
            async with self._client.stream(
                "POST", "/chat/completions", json=self._payload(messages, stream=True)
            ) as response:
                if response.status_code != 200:
                    await response.aread()
                    raise self._http_error(response)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        return
                    event = json.loads(data)
                    if event.get("error"):
                        raise AIProviderError("The cloud model reported an error.")
                    for choice in event.get("choices", []):
                        chunk = (choice.get("delta") or {}).get("content")
                        if chunk:
                            yield chunk
        except httpx.ConnectError as exc:
            raise AIUnavailableError("Can't reach the cloud model (no internet?).") from exc
        except httpx.TimeoutException as exc:
            raise AIProviderError("The cloud model took too long to respond.") from exc
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            logger.warning("Cloud request failed: %s", type(exc).__name__)
            raise AIProviderError("Lost connection to the cloud model.") from exc

    async def complete_json(
        self, messages: list[ChatMessage], schema: dict[str, Any]
    ) -> dict[str, Any]:
        instruction = (
            "Reply with only a JSON object that matches this JSON schema:\n"
            + json.dumps(schema, ensure_ascii=False)
        )
        msgs = list(messages)
        if msgs and msgs[0].role == "system":
            msgs[0] = ChatMessage("system", msgs[0].content + "\n\n" + instruction)
        else:
            msgs.insert(0, ChatMessage("system", instruction))
        self._check_cooldown()
        payload = self._payload(msgs, response_format={"type": "json_object"})
        payload["temperature"] = 0
        try:
            response = await self._client.post("/chat/completions", json=payload)
        except httpx.ConnectError as exc:
            raise AIUnavailableError("Can't reach the cloud model.") from exc
        except httpx.HTTPError as exc:
            raise AIProviderError("The cloud model did not respond.") from exc
        if response.status_code != 200:
            raise self._http_error(response)
        try:
            data = json.loads(response.json()["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("The cloud model returned invalid JSON.") from exc
        if not isinstance(data, dict):
            raise AIProviderError("The cloud model returned invalid JSON.")
        return data

    async def status(self) -> ProviderStatus:
        now = time.monotonic()
        if self._status_cache and now - self._status_cache[0] < 60:
            return self._status_cache[1]
        try:
            response = await self._client.get("/models", timeout=8.0)
            if response.status_code != 200:
                raise self._http_error(response)
            models = sorted(m["id"] for m in response.json().get("data", []))
            result = ProviderStatus(
                provider=self.name,
                model=self.model,
                available=True,
                model_installed=self.model in models,
                installed_models=models,
                error=None if self.model in models else f"Model '{self.model}' is not offered by this service",
            )
        except (httpx.HTTPError, AIProviderError, ValueError, KeyError) as exc:
            message = str(exc) if isinstance(exc, AIProviderError) else "Cloud model not reachable"
            result = ProviderStatus(
                provider=self.name, model=self.model, available=False, model_installed=False, error=message
            )
        self._status_cache = (now, result)
        return result

    async def aclose(self) -> None:
        await self._client.aclose()

    def _http_error(self, response: httpx.Response) -> AIProviderError:
        code = response.status_code
        if code == 401:
            return AIProviderError("The cloud API key is wrong or expired. Check ALEXA_CLOUD_API_KEY in .env.")
        if code == 429:
            try:
                wait = float(response.headers.get("retry-after", "10"))
            except ValueError:
                wait = 10.0
            self._cooldown_until = time.monotonic() + min(max(wait, 1.0), 300.0)
            logger.info("Cloud model %s rate-limited for %.0f s", self.model, wait)
            return AIProviderError("Cloud model limit reached for now.")
        if code == 404:
            return AIProviderError(f"The cloud model '{self.model}' was not found.")
        return AIProviderError(f"The cloud model returned an error ({code}).")


class FallbackProvider(AIProvider):
    """Use `primary`; if it fails before replying, use `fallback`. Chains nest:
    FallbackProvider(FallbackProvider(big cloud, small cloud), local Ollama)."""

    def __init__(self, primary: AIProvider, fallback: AIProvider) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = f"{primary.name}+{fallback.name}"
        self.model = primary.model
        self.last_used: AIProvider = primary

    async def stream_chat(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        started = False
        try:
            async for chunk in self.primary.stream_chat(messages):
                started = True
                self.last_used = self.primary
                yield chunk
            if started:
                return
        except AIProviderError as exc:
            if started:
                raise
            logger.info("%s failed (%s); using %s", self.primary.model, exc, self.fallback.model)
        self.last_used = self.fallback
        async for chunk in self.fallback.stream_chat(messages):
            yield chunk

    async def complete_json(
        self, messages: list[ChatMessage], schema: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            result = await self.primary.complete_json(messages, schema)
            self.last_used = self.primary
            return result
        except AIProviderError as exc:
            logger.info("%s JSON call failed (%s); using %s", self.primary.model, exc, self.fallback.model)
        self.last_used = self.fallback
        return await self.fallback.complete_json(messages, schema)

    @property
    def answered_by(self) -> AIProvider:
        """The provider that actually answered the last call (follows nested chains)."""
        used = self.last_used
        return used.answered_by if isinstance(used, FallbackProvider) else used

    @property
    def smart(self) -> bool:
        """True when the big cloud model answered the last call."""
        return self.last_used is self.primary

    async def status(self) -> ProviderStatus:
        primary = await self.primary.status()
        if primary.available and primary.model_installed:
            return primary
        local = await self.fallback.status()
        note = f"Cloud model unavailable ({primary.error}); using local {local.model}"
        return ProviderStatus(
            provider=local.provider,
            model=local.model,
            available=local.available,
            model_installed=local.model_installed,
            installed_models=local.installed_models,
            error=note if local.available else local.error,
        )

    async def aclose(self) -> None:
        await self.primary.aclose()
        await self.fallback.aclose()
