"""Deterministic provider for tests and for running Alexa without a model."""

from collections.abc import AsyncIterator
from typing import Any

from app.ai.provider import AIProvider, AIProviderError, ChatMessage, ProviderStatus


class FakeProvider(AIProvider):
    name = "fake"

    def __init__(
        self,
        reply: str = "Hello! I'm Alexa.",
        *,
        chunk_size: int = 4,
        error: AIProviderError | None = None,
        fail_after_chunks: int | None = None,
        json_reply: dict[str, Any] | None = None,
        json_error: AIProviderError | None = None,
    ) -> None:
        self.model = "fake-model"
        self.reply = reply
        self.chunk_size = chunk_size
        self.error = error
        self.fail_after_chunks = fail_after_chunks
        self.json_reply = json_reply or {}
        self.json_error = json_error
        self.calls: list[list[ChatMessage]] = []
        self.json_calls: list[list[ChatMessage]] = []

    async def stream_chat(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        self.calls.append(list(messages))
        if self.error and self.fail_after_chunks is None:
            raise self.error
        for index in range(0, len(self.reply), self.chunk_size):
            if self.fail_after_chunks is not None and index // self.chunk_size >= self.fail_after_chunks:
                raise self.error or AIProviderError("fake failure")
            yield self.reply[index : index + self.chunk_size]

    async def complete_json(
        self, messages: list[ChatMessage], schema: dict[str, Any]
    ) -> dict[str, Any]:
        self.json_calls.append(list(messages))
        if self.json_error:
            raise self.json_error
        return dict(self.json_reply)

    async def status(self) -> ProviderStatus:
        return ProviderStatus(
            provider=self.name,
            model=self.model,
            available=self.error is None,
            model_installed=True,
            installed_models=[self.model],
        )
