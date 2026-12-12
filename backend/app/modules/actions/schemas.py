from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.core.time import as_utc

UTCDateTime = Annotated[datetime, AfterValidator(as_utc)]


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    summary: str
    payload: dict[str, Any]
    risk: Literal["low", "high"]
    status: Literal["awaiting", "executing", "done", "failed", "rejected"]
    result: dict[str, Any] | None
    verified: bool | None
    verification_note: str | None
    error: str | None
    created_at: UTCDateTime
    decided_at: UTCDateTime | None
    completed_at: UTCDateTime | None


class ApproveRequest(BaseModel):
    """Optional edits the user made on the card before approving."""

    edits: dict[str, Any] | None = None
