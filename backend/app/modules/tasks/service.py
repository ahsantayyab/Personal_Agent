"""Task and reminder logic. The database is the source of truth for the calendar."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.time import as_utc, utcnow
from app.modules.notifications.models import Notification
from app.modules.tasks.models import Reminder, Task

RECURRENCE_STEP = {"daily": timedelta(days=1), "weekly": timedelta(weeks=1)}


def list_tasks(
    db: Session,
    *,
    status: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = 500,
) -> Sequence[Task]:
    query = select(Task)
    if status:
        query = query.where(Task.status == status)
    # SQLite stores UTC without an offset, so always compare in UTC.
    if start:
        query = query.where(Task.scheduled_at >= as_utc(start))
    if end:
        query = query.where(Task.scheduled_at < as_utc(end))
    query = query.order_by(Task.scheduled_at.is_(None), Task.scheduled_at, Task.id).limit(limit)
    return db.scalars(query).all()


def get_task(db: Session, task_id: int) -> Task | None:
    return db.get(Task, task_id)


def _schedule_start_reminder(task: Task, now: datetime) -> None:
    if task.scheduled_at and as_utc(task.scheduled_at) > now - timedelta(minutes=1):
        task.reminders.append(Reminder(remind_at=task.scheduled_at, kind="start"))


def _cancel_reminders(task: Task) -> None:
    for reminder in task.reminders:
        if reminder.status == "scheduled":
            reminder.status = "cancelled"


def _mark_notifications_read(db: Session, task: Task, now: datetime) -> None:
    db.execute(
        update(Notification)
        .where(Notification.task_id == task.id, Notification.read_at.is_(None))
        .values(read_at=now)
    )


def create_task(
    db: Session,
    *,
    title: str,
    scheduled_at: datetime | None = None,
    duration_minutes: int | None = None,
    recurrence: str = "none",
    notes: str = "",
    now: datetime | None = None,
) -> Task:
    now = now or utcnow()
    task = Task(
        title=title.strip(),
        notes=notes,
        scheduled_at=as_utc(scheduled_at) if scheduled_at else None,
        duration_minutes=duration_minutes,
        recurrence=recurrence,
    )
    db.add(task)
    _schedule_start_reminder(task, now)
    db.flush()
    return task


def update_task(db: Session, task: Task, changes: dict, now: datetime | None = None) -> Task:
    now = now or utcnow()
    reschedule = False
    for field in ("title", "notes", "duration_minutes", "recurrence"):
        if changes.get(field) is not None:
            setattr(task, field, changes[field])
    if changes.get("clear_schedule"):
        task.scheduled_at = None
        reschedule = True
    elif changes.get("scheduled_at") is not None:
        task.scheduled_at = as_utc(changes["scheduled_at"])
        reschedule = True
    if reschedule:
        _cancel_reminders(task)
        if task.status == "pending":
            _schedule_start_reminder(task, now)
    task.updated_at = now
    db.flush()
    return task


def _spawn_next_occurrence(db: Session, task: Task, now: datetime) -> Task | None:
    step = RECURRENCE_STEP.get(task.recurrence)
    if not step or not task.scheduled_at:
        return None
    next_at = as_utc(task.scheduled_at) + step
    while next_at <= now:
        next_at += step
    return create_task(
        db,
        title=task.title,
        notes=task.notes,
        scheduled_at=next_at,
        duration_minutes=task.duration_minutes,
        recurrence=task.recurrence,
        now=now,
    )


def finish_task(db: Session, task: Task, status: str, now: datetime | None = None) -> Task:
    """Mark done or skipped. Recurring tasks get their next occurrence."""
    now = now or utcnow()
    was_pending = task.status == "pending"
    task.status = status
    task.completed_at = now if status == "done" else None
    task.updated_at = now
    _cancel_reminders(task)
    _mark_notifications_read(db, task, now)
    if was_pending:
        _spawn_next_occurrence(db, task, now)
    db.flush()
    return task


def reopen_task(db: Session, task: Task, now: datetime | None = None) -> Task:
    now = now or utcnow()
    task.status = "pending"
    task.completed_at = None
    task.updated_at = now
    _schedule_start_reminder(task, now)
    db.flush()
    return task


def snooze_task(db: Session, task: Task, minutes: int, now: datetime | None = None) -> Task:
    now = now or utcnow()
    _cancel_reminders(task)
    _mark_notifications_read(db, task, now)
    task.reminders.append(Reminder(remind_at=now + timedelta(minutes=minutes), kind="start"))
    task.updated_at = now
    db.flush()
    return task


def delete_task(db: Session, task: Task) -> None:
    db.delete(task)
