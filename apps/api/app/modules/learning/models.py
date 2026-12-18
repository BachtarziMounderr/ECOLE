"""Learner-side state shared by both learning paths (§22)."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, UUIDPk, pg_enum


class LevelSource(enum.StrEnum):
    PLACEMENT = "placement"
    SCHOOL = "school"  # starting level set by the school (§23)
    COMPLETE_BEGINNER = "complete_beginner"
    LEVEL_CHANGE = "level_change"


class LearnerLanguage(UUIDPk, Base):
    __tablename__ = "learner_languages"
    __table_args__ = (UniqueConstraint("user_id", "language_code"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    level_source: Mapped[LevelSource] = mapped_column(pg_enum(LevelSource, "level_source"))
    path_school_enabled: Mapped[bool] = mapped_column(default=True)
    path_communication_enabled: Mapped[bool] = mapped_column(default=True)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_activity_at: Mapped[datetime | None]
    placement_note: Mapped[str | None] = mapped_column(String(200))
