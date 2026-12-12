from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from app.core.time import as_utc
from app.modules.actions.schemas import ActionOut

UTCDateTime = Annotated[datetime, AfterValidator(as_utc)]

MAX_MESSAGE_LENGTH = 8000


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: Literal["user", "assistant"]
    content: str
    status: Literal["complete", "interrupted", "error"]
    model: str | None
    created_at: UTCDateTime
    action: ActionOut | None = None


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class MessageCreate(BaseModel):
    content: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_LENGTH),
    ]
