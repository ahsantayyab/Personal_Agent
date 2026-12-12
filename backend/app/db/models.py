"""Import every module that defines ORM models here, so Alembic and the ORM can see them."""

from app.db.base import Base
from app.modules.actions import models as action_models  # noqa: F401
from app.modules.auth import models as auth_models  # noqa: F401
from app.modules.memory import models as memory_models  # noqa: F401
from app.modules.planning import models as planning_models  # noqa: F401
from app.modules.chat import models as chat_models  # noqa: F401
from app.modules.notifications import models as notification_models  # noqa: F401
from app.modules.tasks import models as task_models  # noqa: F401

__all__ = ["Base"]
