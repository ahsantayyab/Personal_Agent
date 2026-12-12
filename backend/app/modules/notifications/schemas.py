from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.core.time import as_utc

UTCDateTime = Annotated[datetime, AfterValidator(as_utc)]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    title: str
    body: str
    task_id: int | None
    created_at: UTCDateTime
    read_at: UTCDateTime | None
