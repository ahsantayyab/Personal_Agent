"""Preferences (planning, quiet hours) and proposed / approved day plans."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.db.base import Base


class Preference(Base):
    __tablename__ = "preferences"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


class Plan(Base):
    """A day plan. Approving it schedules the tasks; it never changes anything by itself."""

    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("status IN ('proposed', 'approved', 'rejected', 'replaced')", name="status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[str] = mapped_column(String(10), index=True)  # local YYYY-MM-DD
    status: Mapped[str] = mapped_column(String(10), default="proposed")
    # [{"task_id", "title", "start", "end", "fixed"}] with local "HH:MM" times
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    unplaced: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
