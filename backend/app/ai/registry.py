"""Create the configured AI provider."""

from fastapi import Request

from app.ai.ollama import OllamaProvider
from app.ai.provider import AIProvider
from app.core.config import Settings


def create_provider(settings: Settings) -> AIProvider:
    if settings.ai_provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ai_model,
            context_tokens=settings.ai_context_tokens,
            temperature=settings.ai_temperature,
            timeout_seconds=settings.ai_timeout_seconds,
        )
    raise ValueError(f"Unsupported AI provider: {settings.ai_provider}")


def get_ai_provider(request: Request) -> AIProvider:
    """FastAPI dependency."""
    return request.app.state.ai_provider
