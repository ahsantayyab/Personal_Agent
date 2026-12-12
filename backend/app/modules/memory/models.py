"""Things the user asked Alexa to remember. Searched with SQLite FTS5 (see migration 0004)."""

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.db.base import Base

CATEGORIES = ("personal", "preference", "routine", "project", "people", "other")


class Memory(Base):
    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint(f"category IN {CATEGORIES!r}", name="category"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(20), default="other")
    # Sensitive memories are shown to the user but never sent to an AI model.
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(20), default="chat")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
