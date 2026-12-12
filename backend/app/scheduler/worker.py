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
from app.modules.planning import preferences as prefs_service
from app.modules.planning.planner import to_minutes
from app.scheduler.backup import backup_database
from app.modules.notifications.models import Notification
from app.modules.tasks.models import Reminder, Task

logger = logging.getLogger("alexa.scheduler")

BATCH_SIZE = 50


def _local_time(value: datetime, timezone: str) -> str:
    return as_utc(value).astimezone(ZoneInfo(timezone)).strftime("%I:%M %p").lstrip("0")


def _has_scheduled(task: Task, kind: str) -> bool:
    return any(r.kind == kind and r.status == "scheduled" for r in task.reminders)


def in_quiet_hours(minutes: int, start: str, end: str) -> bool:
    begin, finish = to_minutes(start), to_minutes(end)
    if begin <= finish:
        return begin <= minutes < finish
    return minutes >= begin or minutes < finish  # crosses midnight


def _quiet_end_after(now: datetime, timezone: str, end: str) -> datetime:
    tz = ZoneInfo(timezone)
    local = as_utc(now).astimezone(tz)
    hours, minutes = map(int, end.split(":"))
    candidate = local.replace(hour=hours, minute=minutes, second=0, microsecond=0)
    if candidate <= local:
        candidate += timedelta(days=1)
    return as_utc(candidate)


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

    prefs = prefs_service.load(db)
    local = as_utc(now).astimezone(ZoneInfo(settings.timezone))
    quiet = prefs.quiet_enabled and in_quiet_hours(local.hour * 60 + local.minute, prefs.quiet_start, prefs.quiet_end)

    created: list[Notification] = []
    for reminder in due:
        task = reminder.task
        if quiet and reminder.kind == "follow_up" and task.status == "pending":
            # Don't nag at night: ask "did you do it?" when quiet hours end.
            reminder.remind_at = _quiet_end_after(now, settings.timezone, prefs.quiet_end)
            continue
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
                body=f"This was planned for {when}, but Alexa wasn't running. Do you want to reschedule it?",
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


def maybe_planning_prompt(
    db: Session, settings: Settings, notifier: Notifier, now: datetime | None = None
) -> Notification | None:
    """Once a day at the user's planning time: "Shall we plan tomorrow?" (never during quiet hours)."""
    now = now or utcnow()
    prefs = prefs_service.load(db)
    if not prefs.planning_enabled:
        return None
    local = as_utc(now).astimezone(ZoneInfo(settings.timezone))
    minutes = local.hour * 60 + local.minute
    planning = to_minutes(prefs.planning_time)
    today = local.date().isoformat()
    # Only within 3 hours after the planning time (not at random times after a restart).
    if not (planning <= minutes < planning + 180) or prefs_service.get_state(db, "last_planning_prompt") == today:
        return None
    if prefs.quiet_enabled and in_quiet_hours(minutes, prefs.quiet_start, prefs.quiet_end):
        return None
    prefs_service.set_state(db, "last_planning_prompt", today)
    notification = Notification(
        kind="planning",
        title="Kal ka plan banayein?",
        body="Boliye “kal ka plan banao”, main aap ke kaamon se schedule bana doongi.",
    )
    db.add(notification)
    db.commit()
    notifier.deliver(notification.title, notification.body)
    return notification


def maybe_backup(db: Session, settings: Settings, now: datetime | None = None) -> bool:
    """Back up the database once a day."""
    if not settings.backup_enabled:
        return False
    now = now or utcnow()
    last = prefs_service.get_state(db, "last_backup")
    if last and now - as_utc(datetime.fromisoformat(last)) < timedelta(hours=24):
        return False
    target = backup_database(settings.database_url, settings.backup_dir, now, keep=settings.backup_keep)
    prefs_service.set_state(db, "last_backup", now.isoformat())
    db.commit()
    return target is not None


class SchedulerWorker:
    def __init__(
        self, session_factory: sessionmaker[Session], settings: Settings, notifier: Notifier
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.notifier = notifier

    def tick(self) -> int:
        with self.session_factory() as db:
            sent = len(process_due_reminders(db, self.settings, self.notifier))
        for job in (
            lambda db: maybe_planning_prompt(db, self.settings, self.notifier),
            lambda db: maybe_backup(db, self.settings),
        ):
            try:
                with self.session_factory() as db:
                    job(db)
            except Exception:  # a failing extra job must not block reminders
                logger.exception("Scheduler job failed")
        return sent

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
