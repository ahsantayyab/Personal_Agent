"""Application settings, loaded from environment variables and the project `.env` file.

All variables use the ``AURA_`` prefix (e.g. ``AURA_PORT=8000``). See `.env.example`.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[3] is the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = PROJECT_ROOT / "backend"
DATA_DIR = PROJECT_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AURA_",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AURA AI"
    environment: Literal["development", "production", "test"] = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: str = f"sqlite:///{(DATA_DIR / 'aura.db').as_posix()}"
    auto_migrate: bool = True

    timezone: str = "Asia/Karachi"
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"

    # --- AI provider ---
    ai_provider: Literal["ollama"] = "ollama"
    ai_model: str = "qwen3:1.7b"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ai_context_tokens: int = Field(default=4096, ge=512, le=131072)
    ai_temperature: float = Field(default=0.6, ge=0.0, le=2.0)
    # Max seconds to wait for the model to start replying (includes model load time).
    ai_timeout_seconds: float = Field(default=180, gt=0)
    # How many previous messages are sent to the model as context.
    ai_history_messages: int = Field(default=12, ge=0, le=100)

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown IANA timezone: {value!r}") from exc
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
