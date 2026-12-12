"""FastAPI application factory.

Run in development (from the `backend` folder):
    python -m uvicorn app.main:create_app --factory --reload --reload-dir app --port 8000
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.ai.provider import AIProvider
from app.ai.registry import create_provider
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.migrate import run_migrations
from app.db.session import create_db_engine, create_session_factory
from app.frontend import mount_frontend
from app.modules.ai_status.router import router as ai_status_router
from app.modules.chat.router import router as chat_router
from app.modules.health.router import router as health_router

logger = logging.getLogger("aura")


def create_app(settings: Settings | None = None, ai_provider: AIProvider | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.auto_migrate:
            run_migrations(settings.database_url)
        logger.info(
            "%s %s started (%s) - AI: %s / %s",
            settings.app_name, __version__, settings.environment,
            app.state.ai_provider.name, app.state.ai_provider.model,
        )
        yield
        await app.state.ai_provider.aclose()
        app.state.engine.dispose()
        logger.info("%s stopped", settings.app_name)

    # Interactive API docs are disabled in production.
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )

    app.state.settings = settings
    app.state.engine = create_db_engine(settings.database_url)
    app.state.session_factory = create_session_factory(app.state.engine)
    app.state.ai_provider = ai_provider or create_provider(settings)

    app.include_router(health_router, prefix="/api")
    app.include_router(ai_status_router, prefix="/api")
    app.include_router(chat_router, prefix="/api")

    # Must be registered last: it contains the catch-all route.
    mount_frontend(app, settings.frontend_dist)

    return app
