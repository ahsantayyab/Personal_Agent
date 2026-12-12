"""Import every module that defines ORM models here, so Alembic can see them."""

from app.db.base import Base
from app.modules.chat import models as chat_models  # noqa: F401

__all__ = ["Base"]
