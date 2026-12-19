"""Level adaptation (Phase 11, §21, DEC-012/021): proposals made from the activity windows,
and the history of the learner's personal level changes."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Float, ForeignKey, Index, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, UUIDPk, pg_enum
from app.domain.leveling import Direction
from app.modules.memory.models import LearningPath


class ProposalStatus(enum.StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    # The level changed by another way (placement, the other path's proposal): no longer valid.
    EXPIRED = "expired"


class ProposalOutcome(enum.StrEnum):
    LEVEL_UP = "level_up"
    REINFORCEMENT = "reinforcement"  # DEC-012: targeted reinforcement, level unchanged
    LEVEL_DOWN = "level_down"  # only when the learner explicitly asks for it


class LevelChangeReason(enum.StrEnum):
    PROPOSAL_UP = "proposal_up"
    PROPOSAL_DOWN = "proposal_down"


class LevelProposal(UUIDPk, Base):
    __tablename__ = "level_proposals"
    __table_args__ = (
        Index("ix_level_proposals_user_language", "user_id", "language_code"),
        # One open proposal per learner, language and path.
        Index(
            "uq_level_proposals_one_pending",
            "user_id",
            "language_code",
            "path",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    path: Mapped[LearningPath] = mapped_column(pg_enum(LearningPath, "learning_path"))
    direction: Mapped[Direction] = mapped_column(pg_enum(Direction, "level_direction"))
    from_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    to_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    window_avg: Mapped[float] = mapped_column(Float)
    window_size: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[ProposalStatus] = mapped_column(pg_enum(ProposalStatus, "proposal_status"))
    outcome: Mapped[ProposalOutcome | None] = mapped_column(
        pg_enum(ProposalOutcome, "proposal_outcome")
    )
    created_at: Mapped[datetime]
    decided_at: Mapped[datetime | None]


class LevelChange(UUIDPk, Base):
    """Append-only history of the personal level (REQ-LVL-006: timestamped decisions)."""

    __tablename__ = "level_changes"
    __table_args__ = (Index("ix_level_changes_user_language", "user_id", "language_code"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    from_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    to_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    reason: Mapped[LevelChangeReason] = mapped_column(
        pg_enum(LevelChangeReason, "level_change_reason")
    )
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("level_proposals.id", ondelete="SET NULL")
    )
    changed_at: Mapped[datetime]
