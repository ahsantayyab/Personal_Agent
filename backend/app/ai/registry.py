"""Create the configured AI provider."""

from fastapi import Request

from app.ai.cloud import CloudProvider, FallbackProvider
from app.ai.ollama import OllamaProvider
from app.ai.provider import AIProvider
from app.core.config import Settings


def create_provider(settings: Settings) -> AIProvider:
    local = OllamaProvider(
        base_url=settings.ollama_base_url,
        model=settings.ai_model,
        context_tokens=settings.ai_context_tokens,
        temperature=settings.ai_temperature,
        timeout_seconds=settings.ai_timeout_seconds,
    )
    key = settings.cloud_api_key.get_secret_value().strip() if settings.cloud_api_key else ""
    if settings.ai_provider == "ollama" or not key:
        if settings.ai_provider == "cloud":
            raise ValueError("AURA_AI_PROVIDER=cloud needs AURA_CLOUD_API_KEY")
        return local
    cloud = CloudProvider(
        base_url=settings.cloud_base_url,
        api_key=key,
        model=settings.cloud_model,
        temperature=settings.ai_temperature,
        timeout_seconds=settings.cloud_timeout_seconds,
    )
    return FallbackProvider(cloud, local)


def get_ai_provider(request: Request) -> AIProvider:
    """FastAPI dependency."""
    return request.app.state.ai_provider
