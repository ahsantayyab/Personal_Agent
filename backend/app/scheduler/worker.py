"""Deterministic reminder loop. Runs inside the backend process; never depends on the LLM.

Every few seconds it sends reminders whose time has come (from the `reminders`
table), creates follow-ups ("Did you finish?"), and reports reminders that were
missed while the computer was off. Because all state lives in the database, a
restart loses nothing.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.time import as_utc, utcnow
from app.modules.notifications.desktop import Notifier
from app.modules.notifications.models import Notification
from app.modules.tasks.models import Reminder, Task

logger = logging.getLogger("aura.scheduler")

BATCH_SIZE = 50


def _local_time(value: datetime, timezone: str) -> str:
    return as_utc(value).astimezone(ZoneInfo(timezone)).strftime("%I:%M %p").lstrip("0")


def _has_scheduled(task: Task, kind: str) -> bool:
    return any(r.kind == kind and r.status == "scheduled" for r in task.reminders)


def process_due_reminders(
    db: Session, settings: Settings, notifier: Notifier, now: datetime | None = None
) -> list[Notification]:
    """Handle every reminder that is due. Returns the notifications created."""
    now = now or utcnow()
    due = db.scalars(
        select(Reminder)
        .where(Reminder.status == "scheduled", Reminder.remind_at <= now)
        .order_by(Reminder.remind_at)
        .limit(BATCH_SIZE)
    ).all()

    created: list[Notification] = []
    for reminder in due:
        task = reminder.task
        reminder.sent_at = now
        if task.status != "pending":
            reminder.status = "cancelled"
            continue
        reminder.status = "sent"

        late = now - as_utc(reminder.remind_at)
        when = _local_time(task.scheduled_at or reminder.remind_at, settings.timezone)

        if late > timedelta(minutes=settings.missed_after_minutes):
            notification = Notification(
                kind="missed",
                title=f"Missed: {task.title}",
                body=f"This was planned for {when}, but AURA wasn't running. Do you want to reschedule it?",
                task_id=task.id,
            )
        elif reminder.kind == "start":
            notification = Notification(
                kind="reminder",
                title=task.title,
                body=f"It's time for this task ({when}). Let's focus on it!",
                task_id=task.id,
            )
            if not _has_scheduled(task, "follow_up"):
                minutes = task.duration_minutes or settings.follow_up_minutes
                task.reminders.append(
                    Reminder(remind_at=now + timedelta(minutes=minutes), kind="follow_up")
                )
        else:
            notification = Notification(
                kind="follow_up",
                title=f"Did you finish: {task.title}?",
                body="Mark it done, snooze it, or skip it.",
                task_id=task.id,
            )
        db.add(notification)
        created.append(notification)

    db.commit()

    for notification in created:
        notifier.deliver(notification.title, notification.body)
    if created:
        logger.info("Sent %d reminder(s)", len(created))
    return created


class SchedulerWorker:
    def __init__(
        self, session_factory: sessionmaker[Session], settings: Settings, notifier: Notifier
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.notifier = notifier

    def tick(self) -> int:
        with self.session_factory() as db:
            return len(process_due_reminders(db, self.settings, self.notifier))

    async def run(self) -> None:
        logger.info("Reminder scheduler started (every %ss)", self.settings.scheduler_interval_seconds)
        while True:
            try:
                await asyncio.to_thread(self.tick)
            except asyncio.CancelledError:
                raise
            except Exception:  # never let one bad row stop reminders
                logger.exception("Scheduler tick failed")
            await asyncio.sleep(self.settings.scheduler_interval_seconds)
