"""Import every module's ORM models so Alembic autogenerate sees the full metadata."""

from app.modules.identity import models as identity_models
from app.modules.organization import models as organization_models
from app.modules.platform import models as platform_models
from app.modules.schools import models as schools_models

__all__ = ["identity_models", "organization_models", "platform_models", "schools_models"]
