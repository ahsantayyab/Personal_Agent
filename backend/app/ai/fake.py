"""Deterministic provider for tests and for running AURA without a model."""

from collections.abc import AsyncIterator

from app.ai.provider import AIProvider, AIProviderError, ChatMessage, ProviderStatus


class FakeProvider(AIProvider):
    name = "fake"

    def __init__(
        self,
        reply: str = "Hello! I'm AURA.",
        *,
        chunk_size: int = 4,
        error: AIProviderError | None = None,
        fail_after_chunks: int | None = None,
    ) -> None:
        self.model = "fake-model"
        self.reply = reply
        self.chunk_size = chunk_size
        self.error = error
        self.fail_after_chunks = fail_after_chunks
        self.calls: list[list[ChatMessage]] = []

    async def stream_chat(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        self.calls.append(list(messages))
        if self.error and self.fail_after_chunks is None:
            raise self.error
        for index in range(0, len(self.reply), self.chunk_size):
            if self.fail_after_chunks is not None and index // self.chunk_size >= self.fail_after_chunks:
                raise self.error or AIProviderError("fake failure")
            yield self.reply[index : index + self.chunk_size]

    async def status(self) -> ProviderStatus:
        return ProviderStatus(
            provider=self.name,
            model=self.model,
            available=self.error is None,
            model_installed=True,
            installed_models=[self.model],
        )
