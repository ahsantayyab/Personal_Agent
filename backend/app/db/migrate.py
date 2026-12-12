"""Run Alembic migrations programmatically (used on application startup)."""

import logging

from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_DIR

logger = logging.getLogger("alexa.db")


def build_alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    # ConfigParser treats '%' as interpolation, so escape it.
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    # Don't let Alembic's logging config override the app's logging.
    config.attributes["configure_logger"] = False
    return config


def run_migrations(database_url: str) -> None:
    logger.info("Applying database migrations")
    command.upgrade(build_alembic_config(database_url), "head")
