"""Notifications (§33, DEC-039): the in-app notification centre, the Web Push subscriptions of
each device and the reminder preferences. All three are personal (owner RLS)."""

import enum
import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import ForeignKey, Index, SmallInteger, String, Time, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, UUIDPk, pg_enum

DEFAULT_REMINDER_TIME = time(18, 0)


class NotificationKind(enum.StrEnum):
    DAILY_REVIEWS = "daily_reviews"
    NEW_COMMUNICATION_ACTIVITY = "new_communication_activity"
    LEVEL_PROPOSAL = "level_proposal"
    SYSTEM = "system"


class Notification(UUIDPk, Base):
    """One message of the notification centre; also the queue of pushes to send."""

    __tablename__ = "notifications"
    __table_args__ = (
        # At most one daily reminder per learner and local day (OFFLINE_SYNC §9.3).
        UniqueConstraint("user_id", "daily_key", name="uq_notifications_user_daily_key"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index(
            "ix_notifications_push_pending",
            "created_at",
            postgresql_where=text("push_pending"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[NotificationKind] = mapped_column(pg_enum(NotificationKind, "notification_kind"))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(300))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    daily_key: Mapped[date | None]
    push_pending: Mapped[bool] = mapped_column(server_default=text("false"))
    sent_push_at: Mapped[datetime | None]
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime]


class PushSubscription(UUIDPk, Base):
    """A browser's Web Push subscription. The endpoint belongs to one browser profile: whoever
    subscribes it last owns it."""

    __tablename__ = "push_subscriptions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime]
    last_success_at: Mapped[datetime | None]
    failure_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    daily_reminder_enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    reminder_local_time: Mapped[time] = mapped_column(Time, server_default=text("'18:00'"))
    push_enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    updated_at: Mapped[datetime]
