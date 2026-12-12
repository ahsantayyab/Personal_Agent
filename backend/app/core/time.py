"""Time helpers. The database stores UTC; display and scheduling use the user's timezone."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def local_now(timezone: str) -> datetime:
    return datetime.now(ZoneInfo(timezone))
