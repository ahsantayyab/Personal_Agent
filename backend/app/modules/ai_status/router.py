"""Reports whether the AI runtime is reachable and the configured model is installed."""

from dataclasses import asdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.ai.provider import AIProvider
from app.ai.registry import get_ai_provider

router = APIRouter(prefix="/ai", tags=["ai"])


class AIStatusResponse(BaseModel):
    provider: str
    model: str
    available: bool
    model_installed: bool
    installed_models: list[str]
    error: str | None


@router.get("/status", response_model=AIStatusResponse)
async def ai_status(provider: AIProvider = Depends(get_ai_provider)) -> AIStatusResponse:
    return AIStatusResponse(**asdict(await provider.status()))
