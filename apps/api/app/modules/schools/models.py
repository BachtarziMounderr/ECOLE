"""Schools (tenants) and the languages each school offers."""

import enum
import uuid
from typing import Any

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, Timestamps, UUIDPk, pg_enum


class SchoolStatus(enum.StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class School(UUIDPk, Timestamps, Base):
    __tablename__ = "schools"

    name: Mapped[str] = mapped_column(String(150))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[SchoolStatus] = mapped_column(
        pg_enum(SchoolStatus, "school_status"), default=SchoolStatus.ACTIVE
    )
    country: Mapped[str] = mapped_column(String(2), default="DZ")
    timezone: Mapped[str] = mapped_column(String(64), default="Africa/Algiers")
    contact_email: Mapped[str | None] = mapped_column(CITEXT)
    settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", use_alter=True, name="fk_schools_created_by_users")
    )


class SchoolLanguage(Base):
    __tablename__ = "school_languages"

    school_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), primary_key=True
    )
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"), primary_key=True)
    is_active: Mapped[bool] = mapped_column(default=True)
