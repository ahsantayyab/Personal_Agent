from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.time import as_utc

UTCDateTime = Annotated[datetime, AfterValidator(as_utc)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Recurrence = Literal["none", "daily", "weekly"]


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    notes: str
    scheduled_at: UTCDateTime | None
    duration_minutes: int | None
    status: Literal["pending", "done", "skipped"]
    recurrence: Recurrence
    created_at: UTCDateTime
    completed_at: UTCDateTime | None
    next_reminder_at: UTCDateTime | None


class TaskCreate(BaseModel):
    title: Title
    notes: Annotated[str, StringConstraints(max_length=4000)] = ""
    scheduled_at: UTCDateTime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    recurrence: Recurrence = "none"


class TaskUpdate(BaseModel):
    title: Title | None = None
    notes: Annotated[str, StringConstraints(max_length=4000)] | None = None
    scheduled_at: UTCDateTime | None = None
    clear_schedule: bool = False
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    recurrence: Recurrence | None = None


class SnoozeRequest(BaseModel):
    minutes: int = Field(default=10, ge=1, le=1440)
