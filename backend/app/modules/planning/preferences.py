"""User preferences with defaults. Stored as key/value rows; edited on the Settings page."""

import re
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.modules.planning.models import Preference

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class Preferences(BaseModel):
    day_start: str = "09:00"
    day_end: str = "22:00"
    break_minutes: int = Field(default=10, ge=0, le=60)
    default_duration: int = Field(default=30, ge=5, le=480)
    planning_enabled: bool = True
    planning_time: str = "21:30"
    quiet_enabled: bool = True
    quiet_start: str = "23:30"
    quiet_end: str = "07:00"

    @field_validator("day_start", "day_end", "planning_time", "quiet_start", "quiet_end")
    @classmethod
    def _hhmm(cls, value: str) -> str:
        if not HHMM.match(value):
            raise ValueError("Use HH:MM (24-hour), e.g. 21:30")
        return value


class PreferencesUpdate(BaseModel):
    day_start: str | None = None
    day_end: str | None = None
    break_minutes: int | None = Field(default=None, ge=0, le=60)
    default_duration: int | None = Field(default=None, ge=5, le=480)
    planning_enabled: bool | None = None
    planning_time: str | None = None
    quiet_enabled: bool | None = None
    quiet_start: str | None = None
    quiet_end: str | None = None


def load(db: Session) -> Preferences:
    stored = {row.key: row.value for row in db.query(Preference).all()}
    known = {k: v for k, v in stored.items() if k in Preferences.model_fields}
    try:
        return Preferences(**known)
    except ValueError:
        return Preferences()


def save(db: Session, changes: dict[str, Any]) -> Preferences:
    merged = load(db).model_dump() | {k: v for k, v in changes.items() if v is not None}
    validated = Preferences(**merged)  # raises ValueError on bad input
    for key, value in validated.model_dump().items():
        row = db.get(Preference, key)
        if row is None:
            db.add(Preference(key=key, value=value))
        else:
            row.value = value
    db.flush()
    return validated


def get_state(db: Session, key: str, default: Any = None) -> Any:
    """Internal bookkeeping values (e.g. last backup time), kept in the same table with a '_' prefix."""
    row = db.get(Preference, f"_{key}")
    return row.value if row else default


def set_state(db: Session, key: str, value: Any) -> None:
    row = db.get(Preference, f"_{key}")
    if row is None:
        db.add(Preference(key=f"_{key}", value=value))
    else:
        row.value = value
    db.flush()
