"""Propose a day plan from the user's tasks, and apply it only after approval."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import as_utc, utcnow
from app.modules.planning import preferences as prefs_service
from app.modules.planning.models import Plan
from app.modules.planning.planner import PlanTask, build_plan, hhmm, to_minutes
from app.modules.tasks import service as task_service
from app.modules.tasks.models import Task

MAX_FLEXIBLE = 15


def _local_minutes(value: datetime, tz: ZoneInfo) -> int:
    local = as_utc(value).astimezone(tz)
    return local.hour * 60 + local.minute


def propose_plan(
    db: Session, day: date, *, timezone: str, now_local: datetime, start_at: str | None = None
) -> Plan:
    tz = ZoneInfo(timezone)
    prefs = prefs_service.load(db)
    start_local = datetime.combine(day, time(0), tz)
    end_local = start_local + timedelta(days=1)

    fixed = db.scalars(
        select(Task).where(
            Task.status == "pending",
            Task.scheduled_at >= as_utc(start_local),
            Task.scheduled_at < as_utc(end_local),
        )
    ).all()
    flexible = db.scalars(
        select(Task)
        .where(Task.status == "pending", Task.scheduled_at.is_(None))
        .order_by(Task.id)
        .limit(MAX_FLEXIBLE)
    ).all()
    # Tasks with a placeholder time ("kal gym jana hai", no time said) are movable like anytime tasks.
    tasks = [
        PlanTask(t.id, t.title, t.priority, t.duration_minutes,
                 None if t.time_flexible else _local_minutes(t.scheduled_at, tz))
        for t in fixed
    ] + [PlanTask(t.id, t.title, t.priority, t.duration_minutes) for t in flexible]

    day_start = to_minutes(start_at or prefs.day_start)
    not_before = None
    if day == now_local.date():
        minutes = now_local.hour * 60 + now_local.minute
        not_before = minutes + (5 - minutes % 5) % 5 + 5  # a few minutes from now
    items, unplaced = build_plan(
        tasks,
        day_start=day_start,
        day_end=to_minutes(prefs.day_end),
        break_minutes=prefs.break_minutes,
        default_duration=prefs.default_duration,
        not_before=not_before,
    )
    plan = Plan(
        date=day.isoformat(),
        items=[
            {"task_id": i.task_id, "title": i.title, "start": hhmm(i.start), "end": hhmm(i.end), "fixed": i.fixed}
            for i in items
        ],
        unplaced=[{"task_id": t.task_id, "title": t.title} for t in unplaced],
        params={"day_start": hhmm(day_start), "day_end": prefs.day_end, "break_minutes": prefs.break_minutes},
    )
    db.add(plan)
    db.flush()
    return plan


def approved_plan_for(db: Session, day: str) -> Plan | None:
    return db.scalars(select(Plan).where(Plan.date == day, Plan.status == "approved")).first()


def plan_text(plan: Plan) -> str:
    lines = [f"- {item['start']}–{item['end']} {item['title']}{' (pehle se fixed)' if item['fixed'] else ''}"
             for item in plan.items]
    if plan.unplaced:
        lines.append("\nIn ke liye waqt nahi bacha: " + ", ".join(u["title"] for u in plan.unplaced))
    return "\n".join(lines)


def apply_plan(db: Session, plan: Plan, timezone: str) -> list[int]:
    """Schedule the flexible tasks at their planned times. Returns the task ids changed."""
    tz = ZoneInfo(timezone)
    day = date.fromisoformat(plan.date)
    now = utcnow()
    changed = []
    for item in plan.items:
        if item["fixed"]:
            continue
        task = db.get(Task, item["task_id"])
        if task is None or task.status != "pending":
            continue
        hours, minutes = map(int, item["start"].split(":"))
        start = datetime.combine(day, time(hours, minutes), tz)
        end_hours, end_minutes = map(int, item["end"].split(":"))
        duration = (end_hours * 60 + end_minutes) - (hours * 60 + minutes)
        task_service.update_task(db, task, {"scheduled_at": start, "duration_minutes": duration}, now)
        changed.append(task.id)
    previous = approved_plan_for(db, plan.date)
    if previous is not None and previous.id != plan.id:
        previous.status = "replaced"
    plan.status = "approved"
    plan.decided_at = now
    db.flush()
    return changed
