from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from app.core.time import as_utc

Category = Literal["personal", "preference", "routine", "project", "people", "other"]
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    content: str
    category: Category
    sensitive: bool
    source: str
    created_at: Annotated[datetime, AfterValidator(as_utc)]
    updated_at: Annotated[datetime, AfterValidator(as_utc)]


class MemoryCreate(BaseModel):
    content: Content
    category: Category = "other"
    sensitive: bool | None = None


class MemoryUpdate(BaseModel):
    content: Content | None = None
    category: Category | None = None
    sensitive: bool | None = None
