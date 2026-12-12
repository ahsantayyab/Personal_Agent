"""Tasks (AURA's calendar) and their reminders."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'done', 'skipped')", name="status"),
        CheckConstraint("recurrence IN ('none', 'daily', 'weekly')", name="recurrence"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str] = mapped_column(Text, default="")
    # When the task should happen (UTC). None = no specific time.
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    recurrence: Mapped[str] = mapped_column(String(16), default="none")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    reminders: Mapped[list["Reminder"]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Reminder.remind_at",
    )

    @property
    def next_reminder_at(self) -> datetime | None:
        upcoming = [r.remind_at for r in self.reminders if r.status == "scheduled"]
        return min(upcoming) if upcoming else None


class Reminder(Base):
    """A scheduled notification. The scheduler worker sends due rows; the DB is the source of truth."""

    __tablename__ = "reminders"
    __table_args__ = (
        CheckConstraint("kind IN ('start', 'follow_up')", name="kind"),
        CheckConstraint("status IN ('scheduled', 'sent', 'cancelled')", name="status"),
        Index("ix_reminders_status_remind_at", "status", "remind_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(16), default="start")
    status: Mapped[str] = mapped_column(String(16), default="scheduled")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    task: Mapped[Task] = relationship(back_populates="reminders")
