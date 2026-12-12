"""Provider-independent interface for language models.

The rest of Alexa only talks to `AIProvider`. Adding another runtime (llama.cpp,
an Ollama instance on another machine, a cloud API) means writing one new class.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class ProviderStatus:
    provider: str
    model: str
    available: bool
    model_installed: bool
    installed_models: list[str] = field(default_factory=list)
    error: str | None = None


class AIProviderError(Exception):
    """The model failed to produce a reply. The message is safe to show to the user."""


class AIUnavailableError(AIProviderError):
    """The AI runtime cannot be reached (not running, wrong URL, ...)."""


class AIProvider(ABC):
    name: str
    model: str

    @abstractmethod
    def stream_chat(self, messages: list[ChatMessage]) -> AsyncIterator[str]:
        """Yield the reply in text chunks as the model generates it."""

    @abstractmethod
    async def complete_json(
        self, messages: list[ChatMessage], schema: dict[str, Any]
    ) -> dict[str, Any]:
        """Return a JSON object matching `schema` (structured output). Raises AIProviderError."""

    @abstractmethod
    async def status(self) -> ProviderStatus:
        """Report whether the runtime is reachable and the model is installed."""

    async def chat(self, messages: list[ChatMessage]) -> str:
        return "".join([chunk async for chunk in self.stream_chat(messages)])

    async def aclose(self) -> None:  # noqa: B027 - optional hook
        """Release network resources."""
