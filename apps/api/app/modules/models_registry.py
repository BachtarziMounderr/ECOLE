"""Import every module's ORM models so Alembic autogenerate sees the full metadata."""

from app.modules.communication import models as communication_models
from app.modules.content import models as content_models
from app.modules.identity import models as identity_models
from app.modules.learning import models as learning_models
from app.modules.memory import models as memory_models
from app.modules.notifications import models as notifications_models
from app.modules.organization import models as organization_models
from app.modules.platform import models as platform_models
from app.modules.progress import models as progress_models
from app.modules.school import models as school_models
from app.modules.schools import models as schools_models

__all__ = [
    "communication_models",
    "content_models",
    "identity_models",
    "learning_models",
    "memory_models",
    "notifications_models",
    "organization_models",
    "platform_models",
    "progress_models",
    "school_models",
    "schools_models",
]
