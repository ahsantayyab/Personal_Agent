"""FastAPI application factory.

Run in development (from the `backend` folder):
    python -m uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.migrate import run_migrations
from app.db.session import create_db_engine, create_session_factory
from app.frontend import mount_frontend
from app.modules.health.router import router as health_router

logger = logging.getLogger("aura")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.auto_migrate:
            run_migrations(settings.database_url)
        logger.info("%s %s started (%s)", settings.app_name, __version__, settings.environment)
        yield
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

    app.include_router(health_router, prefix="/api")

    # Must be registered last: it contains the catch-all route.
    mount_frontend(app, settings.frontend_dist)

    return app
