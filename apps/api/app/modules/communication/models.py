"""Parcours 2 — communication (Phase 10; §6, §7, §14, §15; DEC-022/028/037/042/072)."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, UUIDPk, pg_enum
from app.modules.content.models import SCOPE_MATCHES_SCHOOL, ContentScope


class SituationCategory(enum.StrEnum):
    DAILY_LIFE = "daily_life"
    TRAVEL = "travel"
    WORK = "work"
    GENERAL = "general_communication"


class Situation(UUIDPk, Base):
    """A communication situation of the library (§15). The scenario is written for the AI in
    English and played in the learner's target language."""

    __tablename__ = "situations"
    __table_args__ = (CheckConstraint(SCOPE_MATCHES_SCHOOL, name="scope_school"),)

    category: Mapped[SituationCategory] = mapped_column(
        pg_enum(SituationCategory, "situation_category")
    )
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    title_fr: Mapped[str] = mapped_column(String(120))
    objective_fr: Mapped[str] = mapped_column(String(300))
    scenario: Mapped[str] = mapped_column(Text)  # role and goal for the AI
    min_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    max_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    # Words matched against the notions of the bridge P1 → P2 (DEC-028).
    keywords: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    scope: Mapped[ContentScope] = mapped_column(pg_enum(ContentScope, "content_scope"))
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ConversationStatus(enum.StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class Conversation(UUIDPk, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_user_language", "user_id", "language_code"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    situation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("situations.id", ondelete="SET NULL")
    )
    level_snapshot: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    # The bridge's target notions (learner_notions ids) and their worst usage signal so far.
    target_notion_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    target_usage: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    recommended_reason: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[ConversationStatus] = mapped_column(
        pg_enum(ConversationStatus, "conversation_status"), default=ConversationStatus.ACTIVE
    )
    summary: Mapped[str | None] = mapped_column(Text)  # rolling memory (DEC-037)
    summarized_messages: Mapped[int] = mapped_column(default=0)
    user_turns: Mapped[int] = mapped_column(default=0)
    evaluated_utterances: Mapped[int] = mapped_column(default=0)
    correct_utterances: Mapped[int] = mapped_column(default=0)
    score: Mapped[float | None] = mapped_column(Float)  # computed by the backend (DEC-022)
    goal_reached: Mapped[bool] = mapped_column(default=False)
    provider: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_activity_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None]
    purge_after: Mapped[date]  # raw messages are deleted after this date (DEC-042)


class MessageRole(enum.StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class ConversationMessage(UUIDPk, Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (
        Index("ix_conversation_messages_conv", "conversation_id", "created_at"),
        # A retried send (same client id) never creates a second turn.
        UniqueConstraint("user_id", "client_id"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[MessageRole] = mapped_column(pg_enum(MessageRole, "message_role"))
    client_id: Mapped[uuid.UUID | None]  # learner messages: the client's idempotency key
    content: Mapped[str] = mapped_column(Text)
    evaluable: Mapped[bool | None]  # user messages: a production that counts in the score
    wrote_in_target_language: Mapped[bool | None]
    # Assistant messages: expressions worth memorising, offered to the learner (§14).
    new_expressions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    safety_flag: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class FeedbackCategory(enum.StrEnum):
    CORRECT = "correct"
    GRAMMAR = "grammar"
    LEXICAL = "lexical"
    SYNTAX = "syntax"
    LESS_NATURAL = "less_natural"


ERROR_CATEGORIES = frozenset(
    {FeedbackCategory.GRAMMAR, FeedbackCategory.LEXICAL, FeedbackCategory.SYNTAX}
)


class MessageFeedback(UUIDPk, Base):
    """Validated correction of one learner message (§7): kept when messages are purged."""

    __tablename__ = "message_feedback"

    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversation_messages.id", ondelete="SET NULL"), index=True
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[FeedbackCategory] = mapped_column(
        pg_enum(FeedbackCategory, "feedback_category")
    )
    original_span: Mapped[str] = mapped_column(String(300))
    correction: Mapped[str | None] = mapped_column(String(300))
    explanation_fr: Mapped[str] = mapped_column(String(600))
    natural_alternative: Mapped[str | None] = mapped_column(String(300))
    notion_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("notions.id", ondelete="SET NULL")
    )
    severity: Mapped[str] = mapped_column(String(10), default="major")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
