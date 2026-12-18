"""Pedagogical content (§9-§12, DEC-004/010/025/026, DATABASE_SCHEMA §4).

Every row below a course carries the course's `school_id` (NULL for the global library) so
Row-Level Security can isolate schools without joins in the hot path."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, Timestamps, UUIDPk, pg_enum


class ContentScope(enum.StrEnum):
    GLOBAL = "global"  # platform library (super-admin)
    SCHOOL = "school"  # shared within a school
    CLASS = "class"  # a teacher's own content for their classes (default, §11)


class PublicationStatus(enum.StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class BlockKind(enum.StrEnum):
    TEXT = "text"
    EXAMPLE = "example"
    VOCABULARY_LIST = "vocabulary_list"
    DOCUMENT = "document"
    AUDIO_TTS = "audio_tts"


class ExerciseUsage(enum.StrEnum):
    PRACTICE = "practice"
    ASSESSMENT = "assessment"
    REINFORCEMENT = "reinforcement"
    PLACEMENT = "placement"


class ExerciseType(enum.StrEnum):
    MCQ = "mcq"
    FILL_BLANK = "fill_blank"
    MATCHING = "matching"
    ORDERING = "ordering"
    SHORT_ANSWER = "short_answer"
    FREE_TEXT = "free_text"
    LISTENING_MCQ = "listening_mcq"
    FLASHCARD = "flashcard"


class Skill(enum.StrEnum):
    VOCABULARY = "vocabulary"
    GRAMMAR = "grammar"
    READING = "reading"
    LISTENING = "listening"
    WRITING = "writing"


class ExerciseOrigin(enum.StrEnum):
    MANUAL = "manual"
    AI_GENERATED = "ai_generated"
    IMPORTED = "imported"


class ReviewStatus(enum.StrEnum):
    DRAFT = "draft"  # AI or manual draft: never shown to a learner (DEC-026)
    PUBLISHED = "published"
    ARCHIVED = "archived"  # withdrawn; kept for the results that reference it


class NotionKind(enum.StrEnum):
    VOCABULARY = "vocabulary"
    EXPRESSION = "expression"
    GRAMMAR_RULE = "grammar_rule"
    CONCEPT = "concept"
    SENTENCE_STRUCTURE = "sentence_structure"
    NATURAL_PHRASING = "natural_phrasing"
    ERROR_PATTERN = "error_pattern"


SCOPE_MATCHES_SCHOOL = "(scope = 'global') = (school_id IS NULL)"


class Course(UUIDPk, Timestamps, Base):
    __tablename__ = "courses"
    __table_args__ = (CheckConstraint(SCOPE_MATCHES_SCHOOL, name="scope_school"),)

    scope: Mapped[ContentScope] = mapped_column(pg_enum(ContentScope, "content_scope"))
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    cefr_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    sequential_unlock: Mapped[bool] = mapped_column(default=True)
    status: Mapped[PublicationStatus] = mapped_column(
        pg_enum(PublicationStatus, "publication_status"), default=PublicationStatus.DRAFT
    )
    source_course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL")
    )
    published_at: Mapped[datetime | None]


class SchoolLibraryAccess(Base):
    """A global course made available to a school by the platform (§35, REQ-CNT-002)."""

    __tablename__ = "school_library_access"

    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    school_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), primary_key=True
    )
    granted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    granted_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CourseAssignment(UUIDPk, Base):
    __tablename__ = "course_assignments"
    __table_args__ = (
        UniqueConstraint("course_id", "class_id", "group_id", postgresql_nulls_not_distinct=True),
    )

    school_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )
    class_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"))
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    assigned_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    assigned_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Lesson(UUIDPk, Timestamps, Base):
    __tablename__ = "lessons"

    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(150))
    objective: Mapped[str] = mapped_column(Text)
    estimated_minutes: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[PublicationStatus] = mapped_column(
        pg_enum(PublicationStatus, "publication_status"),
        default=PublicationStatus.DRAFT,
    )


class LessonBlock(UUIDPk, Base):
    __tablename__ = "lesson_blocks"
    __table_args__ = (
        Index(
            "ix_lesson_blocks_document",
            text("(body->>'document_id')"),
            postgresql_where=text("kind = 'document'"),
        ),
    )

    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    kind: Mapped[BlockKind] = mapped_column(pg_enum(BlockKind, "block_kind"))
    body: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Exercise(UUIDPk, Timestamps, Base):
    __tablename__ = "exercises"
    __table_args__ = (
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="difficulty_range"),
        CheckConstraint("points BETWEEN 1 AND 20", name="points_range"),
    )

    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE")
    )
    usage: Mapped[ExerciseUsage] = mapped_column(pg_enum(ExerciseUsage, "exercise_usage"))
    type: Mapped[ExerciseType] = mapped_column(pg_enum(ExerciseType, "exercise_type"))
    skill: Mapped[Skill] = mapped_column(pg_enum(Skill, "skill"))
    prompt: Mapped[dict[str, Any]] = mapped_column(JSONB)
    answer_key: Mapped[dict[str, Any]] = mapped_column(JSONB)
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=2)
    points: Mapped[int] = mapped_column(SmallInteger, default=1)
    origin: Mapped[ExerciseOrigin] = mapped_column(
        pg_enum(ExerciseOrigin, "exercise_origin"), default=ExerciseOrigin.MANUAL
    )
    review_status: Mapped[ReviewStatus] = mapped_column(
        pg_enum(ReviewStatus, "review_status"), default=ReviewStatus.DRAFT
    )
    position: Mapped[int] = mapped_column(default=0)
    # AI drafts: the passage of the source that justifies the exercise (anchoring control).
    source_excerpt: Mapped[str | None] = mapped_column(Text)


class Notion(UUIDPk, Base):
    __tablename__ = "notions"
    __table_args__ = (
        Index(
            "uq_notions_key",
            "language_code",
            "scope",
            text("coalesce(school_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            text("coalesce(owner_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            "normalized_key",
            unique=True,
        ),
        CheckConstraint("base_difficulty BETWEEN 1 AND 5", name="base_difficulty_range"),
        CheckConstraint(SCOPE_MATCHES_SCHOOL, name="scope_school"),
    )

    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    kind: Mapped[NotionKind] = mapped_column(pg_enum(NotionKind, "notion_kind"))
    normalized_key: Mapped[str] = mapped_column(String(120))
    scope: Mapped[ContentScope] = mapped_column(pg_enum(ContentScope, "content_scope"))
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    # A learner's personal notion (from Parcours 2, Phase 9): never visible to staff.
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    front: Mapped[str] = mapped_column(String(200))
    back: Mapped[str] = mapped_column(String(300))
    explanation: Mapped[str | None] = mapped_column(Text)
    examples: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    cefr_level: Mapped[str | None] = mapped_column(ForeignKey("cefr_levels.code"))
    base_difficulty: Mapped[int] = mapped_column(SmallInteger, default=2)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ExerciseNotion(Base):
    __tablename__ = "exercise_notions"

    exercise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), primary_key=True
    )
    notion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("notions.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE")
    )


class ExtractionStatus(enum.StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    NO_TEXT = "no_text"  # scanned document: no text layer (REQ-CNT-013)
    FAILED = "failed"


class Document(UUIDPk, Base):
    """An uploaded PDF (REQ-CNT-012). The file lives in private object storage; lessons point to
    it through `document` blocks."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint("page_count BETWEEN 1 AND 100", name="page_count_range"),
    )

    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    original_filename: Mapped[str] = mapped_column(String(200))
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(SmallInteger)
    extraction_status: Mapped[ExtractionStatus] = mapped_column(
        pg_enum(ExtractionStatus, "extraction_status"), default=ExtractionStatus.PENDING
    )
    extracted_text: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    extracted_at: Mapped[datetime | None]


class AIJobKind(enum.StrEnum):
    EXERCISES = "exercises"
    FLASHCARDS = "flashcards"
    NOTIONS = "notions"


class AIJobStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class AIGenerationJob(UUIDPk, Base):
    """A teacher's request for AI drafts (DEC-026, REQ-CNT-014). Everything it creates is a
    `draft` the author reviews; the job keeps only a non-personal summary."""

    __tablename__ = "ai_generation_jobs"
    __table_args__ = (UniqueConstraint("requested_by", "idempotency_key"),)

    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    kind: Mapped[AIJobKind] = mapped_column(pg_enum(AIJobKind, "ai_job_kind"))
    status: Mapped[AIJobStatus] = mapped_column(
        pg_enum(AIJobStatus, "ai_job_status"), default=AIJobStatus.QUEUED
    )
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result_summary: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    provider: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(20))
    error_code: Mapped[str | None] = mapped_column(String(40))
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
