"""Learner-side state shared by both learning paths (§22)."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Float, ForeignKey, Index, SmallInteger, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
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
    # None until the learner takes the placement test or picks "complete beginner" (§19, §20).
    level: Mapped[str | None] = mapped_column(ForeignKey("cefr_levels.code"))
    level_source: Mapped[LevelSource | None] = mapped_column(pg_enum(LevelSource, "level_source"))
    path_school_enabled: Mapped[bool] = mapped_column(default=True)
    path_communication_enabled: Mapped[bool] = mapped_column(default=True)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_activity_at: Mapped[datetime | None]
    placement_note: Mapped[str | None] = mapped_column(String(200))
    # Accepted "reinforce the lower level" (DEC-012): Parcours 2 conversations use this level
    # until the date, the personal level itself is unchanged.
    reinforcement_level: Mapped[str | None] = mapped_column(ForeignKey("cefr_levels.code"))
    reinforcement_until: Mapped[datetime | None]
    # Stopped by the learner: the history stays (§22), the language leaves the dashboard.
    archived_at: Mapped[datetime | None]


# --- Placement test (Phase 7, §19, DEC-070) ----------------------------------------------


class PlacementStatus(enum.StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class PlacementSession(UUIDPk, Base):
    """An adaptive placement test: blocks of items, one level per block. Items and keys come
    from the versioned bank on the server; only the keys served are stored here."""

    __tablename__ = "placement_sessions"
    __table_args__ = (
        Index("ix_placement_sessions_user_language", "user_id", "language_code"),
        Index(
            "uq_placement_sessions_one_open",
            "user_id",
            "language_code",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    status: Mapped[PlacementStatus] = mapped_column(
        pg_enum(PlacementStatus, "placement_status"), default=PlacementStatus.IN_PROGRESS
    )
    bank_version: Mapped[str] = mapped_column(String(20))
    current_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    block_keys: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # {level: success ratio 0..1} of the blocks answered so far.
    results: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict)
    answers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    result_level: Mapped[str | None] = mapped_column(ForeignKey("cefr_levels.code"))
    applied: Mapped[bool] = mapped_column(default=False)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


# --- Parcours 1: progress, assessments, answers (Phase 8, DEC-020, DEC-069) ---------------


class LessonStatus(enum.StrEnum):
    IN_PROGRESS = "in_progress"
    VALIDATED = "validated"
    NEEDS_REINFORCEMENT = "needs_reinforcement"


class LessonProgress(UUIDPk, Base):
    """One row per learner and lesson, written by the backend after each assessment."""

    __tablename__ = "lesson_progress"
    __table_args__ = (UniqueConstraint("user_id", "lesson_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    # School the lesson is followed in (class context); NULL for library courses.
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[LessonStatus] = mapped_column(pg_enum(LessonStatus, "lesson_status"))
    best_score: Mapped[float | None] = mapped_column(Float)
    last_score: Mapped[float | None] = mapped_column(Float)
    attempts: Mapped[int] = mapped_column(default=0)
    validated_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AttemptStatus(enum.StrEnum):
    IN_PROGRESS = "in_progress"
    SCORED = "scored"
    PENDING_AI_SCORING = "pending_ai_scoring"


class AssessmentAttempt(UUIDPk, Base):
    __tablename__ = "assessment_attempts"
    __table_args__ = (Index("ix_assessment_attempts_user_lesson", "user_id", "lesson_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[AttemptStatus] = mapped_column(pg_enum(AttemptStatus, "attempt_status"))
    exercise_ids: Mapped[list[str]] = mapped_column(JSONB)  # the exercises of this attempt
    score: Mapped[float | None] = mapped_column(Float)
    pass_threshold: Mapped[float] = mapped_column(Float)  # threshold in force when started
    passed: Mapped[bool | None]
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    submitted_at: Mapped[datetime | None]
    scored_at: Mapped[datetime | None]
    client_event_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)


class AttemptContext(enum.StrEnum):
    PRACTICE = "practice"
    ASSESSMENT = "assessment"
    REINFORCEMENT = "reinforcement"
    OFFLINE_PRACTICE = "offline_practice"


class ExerciseAttempt(UUIDPk, Base):
    """Append-only record of one answer to a published exercise."""

    __tablename__ = "exercise_attempts"
    __table_args__ = (
        Index("ix_exercise_attempts_user_answered", "user_id", "answered_at"),
        Index("ix_exercise_attempts_school_exercise", "school_id", "exercise_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    exercise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exercises.id", ondelete="CASCADE"))
    assessment_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"), index=True
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE")
    )
    context: Mapped[AttemptContext] = mapped_column(pg_enum(AttemptContext, "attempt_context"))
    answer: Mapped[dict[str, Any]] = mapped_column(JSONB)
    is_correct: Mapped[bool | None]  # NULL = AI correction pending
    score: Mapped[float | None] = mapped_column(Float)  # 0..1
    response_time_ms: Mapped[int | None]
    hint_used: Mapped[bool] = mapped_column(default=False)
    ai_feedback: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    client_event_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)
    answered_at: Mapped[datetime]
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AIPracticeItem(UUIDPk, Base):
    """An exercise generated on the fly for one learner (DEC-026): never counted in a lesson's
    validation nor shown to a teacher; the answer key stays on the server."""

    __tablename__ = "ai_practice_items"
    __table_args__ = (Index("ix_ai_practice_items_user_lesson", "user_id", "lesson_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    batch_id: Mapped[uuid.UUID] = mapped_column(index=True)
    position: Mapped[int] = mapped_column(SmallInteger)
    type: Mapped[str] = mapped_column(String(20))
    skill: Mapped[str] = mapped_column(String(20))
    difficulty: Mapped[int] = mapped_column(SmallInteger)
    prompt: Mapped[dict[str, Any]] = mapped_column(JSONB)
    answer_key: Mapped[dict[str, Any]] = mapped_column(JSONB)
    notion_keys: Mapped[list[str]] = mapped_column(JSONB, default=list)
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    is_correct: Mapped[bool | None]
    score: Mapped[float | None] = mapped_column(Float)
    ai_feedback: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    answered_at: Mapped[datetime | None]
