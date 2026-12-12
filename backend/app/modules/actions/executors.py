"""What each approvable action does, and how its result is verified.

Every executor is a fixed, narrow capability. There is deliberately no
"run any command" executor: a confused model or a malicious email can then at
most *propose* one of these, and the user still has to approve it.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, ClassVar, Literal
from urllib.parse import quote_plus, urlparse
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator
from sqlalchemy.orm import Session

from app.core.time import as_utc
from app.modules.tasks import service as task_service
from app.modules.tasks.models import Task


@dataclass
class ExecutionContext:
    db: Session
    timezone: str
    open_url: Callable[[str], bool]


class ActionExecutor(ABC):
    kind: ClassVar[str]
    risk: ClassVar[Literal["low", "high"]] = "low"
    payload_model: ClassVar[type[BaseModel]]

    @abstractmethod
    def summarize(self, payload: BaseModel, timezone: str) -> str:
        """One line shown on the approval card."""

    @abstractmethod
    def execute(self, ctx: ExecutionContext, payload: BaseModel) -> dict[str, Any]: ...

    @abstractmethod
    def verify(
        self, ctx: ExecutionContext, payload: BaseModel, result: dict[str, Any]
    ) -> tuple[bool, str]:
        """Independently check that the action really happened."""


def format_local(value: datetime, timezone: str) -> str:
    local = as_utc(value).astimezone(ZoneInfo(timezone))
    return local.strftime("%a %d %b, %I:%M %p").replace(" 0", " ")


# ---------- create_task ----------

class CreateTaskPayload(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    scheduled_at: Annotated[datetime, AfterValidator(as_utc)] | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    recurrence: Literal["none", "daily", "weekly"] = "none"
    # True when the user gave a day but no time (09:00 was assumed).
    time_guessed: bool = False


class CreateTaskExecutor(ActionExecutor):
    kind = "create_task"
    payload_model = CreateTaskPayload

    def summarize(self, payload: CreateTaskPayload, timezone: str) -> str:
        when = format_local(payload.scheduled_at, timezone) if payload.scheduled_at else "no time set"
        repeat = "" if payload.recurrence == "none" else f", repeats {payload.recurrence}"
        return f"Add task “{payload.title}” — {when}{repeat}"

    def execute(self, ctx: ExecutionContext, payload: CreateTaskPayload) -> dict[str, Any]:
        task = task_service.create_task(
            ctx.db,
            title=payload.title,
            scheduled_at=payload.scheduled_at,
            duration_minutes=payload.duration_minutes,
            recurrence=payload.recurrence,
        )
        return {"task_id": task.id}

    def verify(self, ctx: ExecutionContext, payload: CreateTaskPayload, result: dict[str, Any]):
        ctx.db.expire_all()
        task = ctx.db.get(Task, result["task_id"])
        if task is None or task.title != payload.title:
            return False, "Task was not found in the database after saving."
        if payload.scheduled_at:
            if task.scheduled_at is None or as_utc(task.scheduled_at) != payload.scheduled_at:
                return False, "Saved time does not match the approved time."
            if task.next_reminder_at is None:
                return True, "Task saved. The time is in the past, so no reminder was scheduled."
            return True, f"Task saved and reminder set for {format_local(task.next_reminder_at, ctx.timezone)}."
        return True, "Task saved (no time, so no reminder)."


# ---------- open_url / youtube_search ----------

def _validate_web_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Only http(s) web addresses can be opened")
    return value


class OpenUrlPayload(BaseModel):
    url: Annotated[str, StringConstraints(max_length=2000), AfterValidator(_validate_web_url)]
    label: Annotated[str, StringConstraints(max_length=200)] = ""


class OpenUrlExecutor(ActionExecutor):
    kind = "open_url"
    payload_model = OpenUrlPayload

    def summarize(self, payload: OpenUrlPayload, timezone: str) -> str:
        return f"Open {payload.label or payload.url} in your browser"

    def execute(self, ctx: ExecutionContext, payload: OpenUrlPayload) -> dict[str, Any]:
        return {"opened": bool(ctx.open_url(payload.url)), "url": payload.url}

    def verify(self, ctx: ExecutionContext, payload: OpenUrlPayload, result: dict[str, Any]):
        if result.get("opened"):
            return True, "Windows confirmed the browser was launched."
        return False, "Windows could not open the browser."


class YoutubeSearchPayload(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""

    @field_validator("query")
    @classmethod
    def _no_urls(cls, value: str) -> str:
        return value.replace("\n", " ")

    @property
    def url(self) -> str:
        if not self.query:
            return "https://www.youtube.com"
        return f"https://www.youtube.com/results?search_query={quote_plus(self.query)}"


class YoutubeSearchExecutor(ActionExecutor):
    kind = "youtube_search"
    payload_model = YoutubeSearchPayload

    def summarize(self, payload: YoutubeSearchPayload, timezone: str) -> str:
        return f"Search YouTube for “{payload.query}”" if payload.query else "Open YouTube"

    def execute(self, ctx: ExecutionContext, payload: YoutubeSearchPayload) -> dict[str, Any]:
        return {"opened": bool(ctx.open_url(payload.url)), "url": payload.url}

    def verify(self, ctx: ExecutionContext, payload: YoutubeSearchPayload, result: dict[str, Any]):
        if result.get("opened"):
            return True, "Windows confirmed the browser was launched."
        return False, "Windows could not open the browser."


EXECUTORS: dict[str, ActionExecutor] = {
    executor.kind: executor
    for executor in (CreateTaskExecutor(), OpenUrlExecutor(), YoutubeSearchExecutor())
}
