"""Memorisation (Phase 9, §16-§18, DEC-023/024/039): one SRS state per learner x notion, its
provenance, and the append-only review events it is projected from."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Sequence,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, UUIDPk, pg_enum

# Global, monotonic: the sync cursor of a learner's notion states (OFFLINE_SYNC §6.2).
STATE_VERSION_SEQ = Sequence("learner_notions_state_version_seq")


class NotionStatus(enum.StrEnum):
    NEW = "new"
    LEARNING = "learning"
    REVIEW = "review"
    MASTERED = "mastered"
    FRAGILE = "fragile"
    SUSPENDED = "suspended"


class LearnerNotion(UUIDPk, Base):
    """Projection of the review events of one notion for one learner (recomputable)."""

    __tablename__ = "learner_notions"
    __table_args__ = (
        UniqueConstraint("user_id", "notion_id"),
        Index("ix_learner_notions_queue", "user_id", "language_code", "due_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    notion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("notions.id", ondelete="CASCADE"), index=True
    )
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    status: Mapped[NotionStatus] = mapped_column(
        pg_enum(NotionStatus, "learner_notion_status"), default=NotionStatus.NEW
    )
    easiness: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[float] = mapped_column(Float, default=0.0)
    repetitions: Mapped[int] = mapped_column(default=0)
    lapses: Mapped[int] = mapped_column(default=0)
    error_count: Mapped[int] = mapped_column(default=0)
    due_at: Mapped[datetime | None]
    last_reviewed_at: Mapped[datetime | None]
    first_seen_at: Mapped[datetime]
    # Set by the learner ("je connais déjà", "ne plus réviser"); the status shows `suspended`.
    suspended_at: Mapped[datetime | None]
    # The rest of the engine state (recent errors and lapses, streak, last outcome).
    engine_state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    state_version: Mapped[int] = mapped_column(
        BigInteger, STATE_VERSION_SEQ, server_default=STATE_VERSION_SEQ.next_value()
    )


class SourceType(enum.StrEnum):
    LESSON = "lesson"
    EXERCISE = "exercise"
    FLASHCARD_DECK = "flashcard_deck"
    CONVERSATION = "conversation"
    CORRECTION = "correction"
    AI_PRACTICE = "ai_practice"


class LearningPath(enum.StrEnum):
    SCHOOL = "school"  # Parcours 1
    COMMUNICATION = "communication"  # Parcours 2


class NotionSource(UUIDPk, Base):
    """Where a learner met a notion (§18): one row per encounter source, deduplicated."""

    __tablename__ = "notion_sources"
    __table_args__ = (UniqueConstraint("learner_notion_id", "source_type", "source_id"),)

    learner_notion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learner_notions.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    source_type: Mapped[SourceType] = mapped_column(pg_enum(SourceType, "notion_source_type"))
    source_id: Mapped[uuid.UUID]
    path: Mapped[LearningPath] = mapped_column(pg_enum(LearningPath, "learning_path"))
    # School the notion was met in (kept after leaving it, DEC-008); NULL outside a school.
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="SET NULL")
    )
    label: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ReviewEventSource(enum.StrEnum):
    LESSON = "lesson"
    TRAINING = "training"
    FLASHCARD = "flashcard"
    CORRECTION = "correction"
    CONVERSATION = "conversation"


class ReviewEvent(Base):
    """Append-only (DEC-039). `id` is the client's UUID when given; never updated."""

    __tablename__ = "review_events"
    __table_args__ = (
        Index("ix_review_events_replay", "learner_notion_id", "reviewed_at"),
        Index("ix_review_events_user_reviewed", "user_id", "reviewed_at"),
        CheckConstraint("grade BETWEEN 0 AND 5", name="grade_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    learner_notion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learner_notions.id", ondelete="CASCADE")
    )
    source: Mapped[ReviewEventSource] = mapped_column(
        pg_enum(ReviewEventSource, "review_event_source")
    )
    # The recorded signals the grade is derived from (replayable, SRS_ALGORITHM §5).
    exercise_type: Mapped[str | None] = mapped_column(String(20))
    correct: Mapped[bool | None]
    partial_score: Mapped[float | None] = mapped_column(Float)
    response_time_ms: Mapped[int | None]
    hint_used: Mapped[bool] = mapped_column(default=False)
    self_rating: Mapped[str | None] = mapped_column(String(10))
    signal: Mapped[str | None] = mapped_column(String(20))
    grade: Mapped[int] = mapped_column(SmallInteger)
    outcome: Mapped[str] = mapped_column(String(12))
    reviewed_at: Mapped[datetime]
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
    clock_adjusted: Mapped[bool] = mapped_column(default=False)
    device_id: Mapped[str | None] = mapped_column(String(64))


class LearnerErrorStat(Base):
    """Recurring errors per learner and notion, both paths (AI_ARCHITECTURE §10)."""

    __tablename__ = "learner_error_stats"
    __table_args__ = (UniqueConstraint("user_id", "notion_id", "path"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    notion_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("notions.id", ondelete="CASCADE"))
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    path: Mapped[str] = mapped_column(String(20))  # school | communication
    occurrences: Mapped[int] = mapped_column(default=0)
    # Timestamps of the occurrences of the last 30 days (recurring = 3 or more).
    recent: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    last_occurred_at: Mapped[datetime]


class NotionLapse(UUIDPk, Base):
    """A notion forgotten (§32, REQ-HIST-004): a review that sent a learned notion back to
    learning. Append-only, written when the projection's lapse count goes up."""

    __tablename__ = "notion_lapses"
    __table_args__ = (Index("ix_notion_lapses_user_occurred", "user_id", "occurred_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    learner_notion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learner_notions.id", ondelete="CASCADE")
    )
    review_event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("review_events.id", ondelete="CASCADE"), unique=True
    )
    occurred_at: Mapped[datetime]
