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
    youtube_search: Callable[[str, int], list[dict[str, Any]]] | None = None
    media_key: Callable[[str, int], None] | None = None


def context_from_app(app: Any, db: Session) -> ExecutionContext:
    """Build the context from the services registered on the FastAPI app (fakes in tests)."""
    state = app.state
    return ExecutionContext(
        db=db,
        timezone=state.settings.timezone,
        open_url=state.open_url,
        youtube_search=getattr(state, "youtube_search", None),
        media_key=getattr(state, "media_key", None),
    )


class ActionExecutor(ABC):
    kind: ClassVar[str]
    risk: ClassVar[Literal["low", "high"]] = "low"
    # True = harmless and reversible (volume, play a video the user picked): runs without a card.
    auto: ClassVar[bool] = False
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


# ---------- YouTube results / play (run directly) ----------

VIDEO_ID_RE = r"^[A-Za-z0-9_-]{11}$"


def youtube_watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


class YoutubeResultsPayload(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    limit: int = Field(default=5, ge=1, le=10)


class YoutubeResultsExecutor(ActionExecutor):
    """Fetch the list of search results (nothing is opened)."""

    kind = "youtube_results"
    payload_model = YoutubeResultsPayload
    auto = True

    def summarize(self, payload: YoutubeResultsPayload, timezone: str) -> str:
        return f"YouTube results for “{payload.query}”"

    def execute(self, ctx: ExecutionContext, payload: YoutubeResultsPayload) -> dict[str, Any]:
        if ctx.youtube_search is None:
            raise RuntimeError("YouTube search is not available")
        return {"query": payload.query, "results": ctx.youtube_search(payload.query, payload.limit)}

    def verify(self, ctx: ExecutionContext, payload: YoutubeResultsPayload, result: dict[str, Any]):
        count = len(result.get("results") or [])
        return (count > 0, f"{count} videos found." if count else "YouTube returned no videos.")


class YoutubePlayPayload(BaseModel):
    video_id: Annotated[str, StringConstraints(pattern=VIDEO_ID_RE)] | None = None
    title: Annotated[str, StringConstraints(max_length=200)] = ""
    # Without a video_id: play the top result for this query.
    query: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class YoutubePlayExecutor(ActionExecutor):
    kind = "youtube_play"
    payload_model = YoutubePlayPayload
    auto = True

    def summarize(self, payload: YoutubePlayPayload, timezone: str) -> str:
        return f"Play “{payload.title or payload.query}” on YouTube"

    def execute(self, ctx: ExecutionContext, payload: YoutubePlayPayload) -> dict[str, Any]:
        video_id, title = payload.video_id, payload.title
        if not video_id:
            if not payload.query or ctx.youtube_search is None:
                raise RuntimeError("Nothing to play")
            found = ctx.youtube_search(payload.query, 1)
            if not found:
                raise RuntimeError(f"No YouTube video found for “{payload.query}”")
            video_id, title = found[0]["id"], found[0]["title"]
        url = youtube_watch_url(video_id)
        return {"opened": bool(ctx.open_url(url)), "url": url, "video_id": video_id, "title": title}

    def verify(self, ctx: ExecutionContext, payload: YoutubePlayPayload, result: dict[str, Any]):
        if result.get("opened"):
            return True, f"Playing: {result.get('title') or result['url']}"
        return False, "Windows could not open the browser."


# ---------- media keys (run directly) ----------

MediaCommand = Literal[
    "volume_up", "volume_down", "set_volume", "mute", "play_pause", "next", "previous"
]


class MediaPayload(BaseModel):
    command: MediaCommand
    # volume_up/down: percent to change (default 10); set_volume: target percent.
    amount: int | None = Field(default=None, ge=0, le=100)


class MediaExecutor(ActionExecutor):
    kind = "media"
    payload_model = MediaPayload
    auto = True

    LABELS: ClassVar[dict[str, str]] = {
        "volume_up": "Volume up",
        "volume_down": "Volume down",
        "set_volume": "Set volume",
        "mute": "Mute / unmute sound",
        "play_pause": "Pause / play",
        "next": "Next track",
        "previous": "Previous track",
    }

    def summarize(self, payload: MediaPayload, timezone: str) -> str:
        label = self.LABELS[payload.command]
        if payload.command in ("volume_up", "volume_down"):
            return f"{label} by {payload.amount or 10}%"
        if payload.command == "set_volume":
            return f"{label} to {payload.amount if payload.amount is not None else 50}%"
        return label

    def execute(self, ctx: ExecutionContext, payload: MediaPayload) -> dict[str, Any]:
        if ctx.media_key is None:
            raise RuntimeError("Media control is not available")
        step = 2  # Windows changes the volume 2% per key press
        if payload.command in ("volume_up", "volume_down"):
            presses = max(1, round((payload.amount or 10) / step))
            ctx.media_key(payload.command, presses)
        elif payload.command == "set_volume":
            target = payload.amount if payload.amount is not None else 50
            ctx.media_key("volume_down", 50)  # to 0%, then up to the target
            if target:
                ctx.media_key("volume_up", round(target / step))
        else:
            ctx.media_key(payload.command, 1)
        return {"sent": True}

    def verify(self, ctx: ExecutionContext, payload: MediaPayload, result: dict[str, Any]):
        # Windows does not report back what a media key did; we can only confirm it was sent.
        return bool(result.get("sent")), "Sent to Windows."


EXECUTORS: dict[str, ActionExecutor] = {
    executor.kind: executor
    for executor in (
        CreateTaskExecutor(),
        OpenUrlExecutor(),
        YoutubeSearchExecutor(),
        YoutubeResultsExecutor(),
        YoutubePlayExecutor(),
        MediaExecutor(),
    )
}
