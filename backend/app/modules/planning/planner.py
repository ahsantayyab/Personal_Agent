"""Deterministic day planner (no AI): fixed-time tasks stay put, flexible tasks fill the gaps
in priority order, with a short break after each task, inside the user's day."""

from dataclasses import dataclass

PRIORITY_ORDER = {"high": 0, "normal": 1, "low": 2}


@dataclass(frozen=True)
class PlanTask:
    task_id: int
    title: str
    priority: str = "normal"
    duration: int | None = None  # minutes
    fixed_start: int | None = None  # minutes since midnight, for tasks that already have a time


@dataclass(frozen=True)
class PlanItem:
    task_id: int
    title: str
    start: int
    end: int
    fixed: bool


def hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def to_minutes(value: str) -> int:
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def build_plan(
    tasks: list[PlanTask],
    *,
    day_start: int,
    day_end: int,
    break_minutes: int = 10,
    default_duration: int = 30,
    not_before: int | None = None,
) -> tuple[list[PlanItem], list[PlanTask]]:
    """Returns (plan items sorted by time, tasks that didn't fit)."""
    items: list[PlanItem] = []
    busy: list[tuple[int, int]] = []  # occupied intervals incl. the break after them
    for task in tasks:
        if task.fixed_start is not None:
            end = task.fixed_start + (task.duration or default_duration)
            items.append(PlanItem(task.task_id, task.title, task.fixed_start, end, True))
            busy.append((task.fixed_start, end + break_minutes))

    earliest = max(day_start, not_before or 0)
    flexible = sorted(
        (t for t in tasks if t.fixed_start is None),
        key=lambda t: (PRIORITY_ORDER.get(t.priority, 1), t.task_id),
    )
    unplaced: list[PlanTask] = []
    for task in flexible:
        duration = task.duration or default_duration
        start = earliest
        for busy_start, busy_end in sorted(busy):
            if start + duration <= busy_start:
                break  # fits before this busy block
            start = max(start, busy_end)
        if start + duration > day_end:
            unplaced.append(task)
            continue
        items.append(PlanItem(task.task_id, task.title, start, start + duration, False))
        busy.append((start, start + duration + break_minutes))
    return sorted(items, key=lambda item: item.start), unplaced
