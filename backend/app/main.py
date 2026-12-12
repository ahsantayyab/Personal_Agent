"""FastAPI application factory.

Run in development (from the `backend` folder):
    python -m uvicorn app.main:create_app --factory --reload --reload-dir app --port 8000
"""

import asyncio
import contextlib
import logging
import webbrowser
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

import app.db.models  # noqa: F401 - registers every ORM model
from app import __version__
from app.ai.provider import AIProvider
from app.ai.registry import create_provider
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.security import install_security
from app.db.migrate import run_migrations
from app.db.session import create_db_engine, create_session_factory
from app.frontend import mount_frontend
from app.modules.actions.router import router as actions_router
from app.modules.ai_status.router import router as ai_status_router
from app.modules.auth.router import router as auth_router
from app.modules.auth.service import LoginThrottle
from app.modules.chat.router import router as chat_router
from app.modules.health.client_log import router as client_log_router
from app.modules.health.router import router as health_router
from app.modules.desktop.media import press_media_key
from app.modules.desktop.websearch import web_search as search_web
from app.modules.desktop.youtube import search_youtube
from app.modules.notifications.desktop import DesktopNotifier, Notifier
from app.modules.memory.router import router as memory_router
from app.modules.notifications.router import router as notifications_router
from app.modules.planning.router import router as planning_router
from app.modules.tasks.router import router as tasks_router
from app.scheduler.worker import SchedulerWorker

logger = logging.getLogger("alexa")


def create_app(
    settings: Settings | None = None,
    ai_provider: AIProvider | None = None,
    open_url: Callable[[str], bool] | None = None,
    notifier: Notifier | None = None,
    youtube_search: Callable[[str, int], list[dict]] | None = None,
    media_key: Callable[[str, int], None] | None = None,
    web_search: Callable[[str, int], list[dict]] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.auto_migrate:
            run_migrations(settings.database_url)
        scheduler_task = None
        if settings.scheduler_enabled:
            scheduler_task = asyncio.create_task(app.state.scheduler.run())
        logger.info(
            "%s %s started (%s) - AI: %s / %s",
            settings.app_name, __version__, settings.environment,
            app.state.ai_provider.name, app.state.ai_provider.model,
        )
        yield
        if scheduler_task:
            scheduler_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await scheduler_task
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
    app.state.open_url = open_url or webbrowser.open
    app.state.youtube_search = youtube_search or search_youtube
    app.state.media_key = media_key or press_media_key
    app.state.web_search = web_search or search_web
    app.state.notifier = notifier or DesktopNotifier(enabled=settings.desktop_notifications)
    app.state.scheduler = SchedulerWorker(app.state.session_factory, settings, app.state.notifier)

    app.state.login_throttle = LoginThrottle()
    install_security(
        app, settings.allowed_hosts, require_login=settings.auth_enabled, docs_public=not settings.is_production
    )

    for router in (
        health_router, ai_status_router, chat_router,
        tasks_router, actions_router, notifications_router,
        auth_router, memory_router, planning_router, client_log_router,
    ):
        app.include_router(router, prefix="/api")

    # Must be registered last: it contains the catch-all route.
    mount_frontend(app, settings.frontend_dist)

    return app
