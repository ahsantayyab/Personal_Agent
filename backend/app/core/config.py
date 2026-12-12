"""Application settings, loaded from environment variables and the project `.env` file.

All variables use the ``ALEXA_`` prefix (e.g. ``ALEXA_PORT=8000``). See `.env.example`.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[3] is the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = PROJECT_ROOT / "backend"
DATA_DIR = PROJECT_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ALEXA_",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Alexa SNA"
    environment: Literal["development", "production", "test"] = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: str = f"sqlite:///{(DATA_DIR / 'alexa.db').as_posix()}"
    auto_migrate: bool = True

    timezone: str = "Asia/Karachi"
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"

    # --- AI provider ---
    # auto = cloud model when ALEXA_CLOUD_API_KEY is set (falls back to Ollama), else Ollama only.
    ai_provider: Literal["auto", "ollama", "cloud"] = "auto"
    ai_model: str = "qwen3:1.7b"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ai_context_tokens: int = Field(default=4096, ge=512, le=131072)
    ai_temperature: float = Field(default=0.6, ge=0.0, le=2.0)
    # Max seconds to wait for the model to start replying (includes model load time).
    ai_timeout_seconds: float = Field(default=180, gt=0)
    # How many previous messages are sent to the model as context.
    ai_history_messages: int = Field(default=12, ge=0, le=100)

    # --- Cloud model (OpenAI-compatible API; default Groq) ---
    cloud_api_key: SecretStr | None = None
    cloud_base_url: str = "https://api.groq.com/openai/v1"
    cloud_model: str = "openai/gpt-oss-120b"
    cloud_backup_model: str | None = "openai/gpt-oss-20b"  # used while the main model is rate-limited
    cloud_timeout_seconds: float = Field(default=60, gt=0)

    # --- Backups (daily copy of the database) ---
    backup_enabled: bool = True
    backup_dir: Path = PROJECT_ROOT / "data" / "backups"
    backup_keep: int = Field(default=7, ge=1, le=90)

    # --- Security ---
    # Single-owner login. Only switch off for automated tests.
    auth_enabled: bool = True
    # True once Alexa is served over HTTPS (Tailscale); cookies then never travel unencrypted.
    session_cookie_secure: bool = False
    # Host names the API answers to (blocks DNS-rebinding attacks from websites).
    allowed_hosts: list[str] = ["127.0.0.1", "localhost"]

    # --- Scheduler & reminders ---
    scheduler_enabled: bool = True
    scheduler_interval_seconds: float = Field(default=20, ge=1, le=600)
    # Ask "did you finish?" this many minutes after a task starts (if it has no duration).
    follow_up_minutes: int = Field(default=30, ge=1, le=1440)
    # Reminders older than this (e.g. laptop was off) are reported as "missed" instead.
    missed_after_minutes: int = Field(default=120, ge=1)
    # Show Windows toast notifications.
    desktop_notifications: bool = True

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
