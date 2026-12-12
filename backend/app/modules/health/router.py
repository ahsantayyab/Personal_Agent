"""Health check: reports whether the API and database are working."""

import logging
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.db.session import get_db

logger = logging.getLogger("alexa.health")

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    version: str
    environment: str
    database: Literal["ok", "error"]
    timezone: str
    server_time: datetime


@router.get("/health", response_model=HealthResponse)
def health(request: Request, response: Response, db: Session = Depends(get_db)) -> HealthResponse:
    settings = request.app.state.settings

    try:
        db.execute(text("SELECT 1"))
        database_status: Literal["ok", "error"] = "ok"
    except SQLAlchemyError:
        logger.exception("Database health check failed")
        database_status = "error"

    overall: Literal["ok", "degraded"] = "ok" if database_status == "ok" else "degraded"
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status=overall,
        app=settings.app_name,
        version=__version__,
        environment=settings.environment,
        database=database_status,
        timezone=settings.timezone,
        server_time=datetime.now(UTC),
    )
