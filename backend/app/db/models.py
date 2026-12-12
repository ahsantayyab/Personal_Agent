"""Import every module that defines ORM models here, so Alembic can see them.

Example (Milestone 2+):
    from app.modules.chat import models as chat_models  # noqa: F401
"""

from app.db.base import Base

__all__ = ["Base"]
