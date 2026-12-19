"""Notification centre, reminder preferences and Web Push subscriptions (§33, DEC-039, DEC-076).

Everything is personal: a user only ever reaches their own rows (owner RLS plus explicit
`user_id` filters); another user's notification is a 404. Notification texts never carry
sensitive data: they can show on a locked screen."""

import uuid
from datetime import date, datetime, time
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import exists, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.pagination import Page, decode_cursor, page_of
from app.core.rate_limit import hit
from app.integrations import webpush
from app.modules.identity.models import User
from app.modules.notifications.models import (
    DEFAULT_REMINDER_TIME,
    Notification,
    NotificationKind,
    NotificationPreference,
    PushSubscription,
)

MAX_SUBSCRIPTIONS = 10  # devices per user; the oldest goes when an 11th subscribes

# --- schemas ----------------------------------------------------------------------------------


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: NotificationKind
    title: str
    body: str
    url: str | None
    read_at: datetime | None
    created_at: datetime


class UnreadOut(BaseModel):
    unread: int


class PreferencesOut(BaseModel):
    daily_reminder_enabled: bool
    reminder_local_time: str  # "HH:MM", in the user's time zone
    timezone: str
    push_enabled: bool
    push_devices: int  # subscribed browsers of this user


class PreferencesIn(BaseModel):
    daily_reminder_enabled: bool
    reminder_local_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    push_enabled: bool

    @field_validator("reminder_local_time")
    @classmethod
    def _quarter(cls, value: str) -> str:
        # Reminders are sent by a job running every 15 minutes.
        if int(value[3:]) % 15:
            raise ValueError("reminder_local_time must be on a quarter hour")
        return value


class PublicKeyOut(BaseModel):
    public_key: str | None  # None: push not configured on this server


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(min_length=80, max_length=200, pattern=r"^[A-Za-z0-9_-]+=*$")
    auth: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+=*$")


class SubscriptionIn(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: SubscriptionKeys
    user_agent: str | None = Field(default=None, max_length=300)


class EndpointIn(BaseModel):
    endpoint: str = Field(max_length=1000)


# --- creation (used by other modules and the jobs) --------------------------------------------


async def _push_ready(session: AsyncSession, user_id: uuid.UUID) -> bool:
    if webpush.VapidKeys.from_settings(*_vapid()) is None:
        return False
    enabled = await session.scalar(
        select(NotificationPreference.push_enabled).where(NotificationPreference.user_id == user_id)
    )
    if enabled is False:
        return False
    return bool(await session.scalar(select(exists().where(PushSubscription.user_id == user_id))))


def _vapid() -> tuple[str, str]:
    settings = get_settings()
    return settings.vapid_private_key.get_secret_value(), settings.vapid_subject


async def notify(
    session: AsyncSession,
    user_id: uuid.UUID,
    kind: NotificationKind,
    title: str,
    body: str,
    *,
    url: str | None = None,
    daily_key: date | None = None,
) -> uuid.UUID | None:
    """Adds a notification to the user's centre and queues its push. With `daily_key`, a second
    notification for the same local day is silently skipped (returns None)."""
    data: dict[str, Any] = {"url": url} if url else {}
    statement = (
        pg_insert(Notification)
        .values(
            id=uuid7(),
            user_id=user_id,
            kind=kind,
            title=title[:120],
            body=body[:300],
            data=data,
            daily_key=daily_key,
            push_pending=await _push_ready(session, user_id),
            created_at=utcnow(),
        )
        .on_conflict_do_nothing(index_elements=["user_id", "daily_key"])
        .returning(Notification.id)
    )
    return await session.scalar(statement)


# --- centre -----------------------------------------------------------------------------------


def _out(row: Notification) -> NotificationOut:
    url = row.data.get("url") if isinstance(row.data, dict) else None
    return NotificationOut(
        id=row.id,
        kind=row.kind,
        title=row.title,
        body=row.body,
        url=url if isinstance(url, str) else None,
        read_at=row.read_at,
        created_at=row.created_at,
    )


async def list_notifications(
    session: AsyncSession, principal: Principal, *, unread: bool, limit: int, cursor: str | None
) -> Page[NotificationOut]:
    query = select(Notification).where(Notification.user_id == principal.user_id)
    if unread:
        query = query.where(Notification.read_at.is_(None))
    after = decode_cursor(cursor)
    if after is not None:
        query = query.where(Notification.id < after)
    rows = list(
        (await session.scalars(query.order_by(Notification.id.desc()).limit(limit + 1))).all()
    )
    last = rows[limit - 1].id if len(rows) > limit else None
    return page_of([_out(r) for r in rows], limit, last)


async def unread_count(session: AsyncSession, principal: Principal) -> UnreadOut:
    count = await session.scalar(
        select(func.count()).where(
            Notification.user_id == principal.user_id, Notification.read_at.is_(None)
        )
    )
    return UnreadOut(unread=int(count or 0))


async def mark_read(
    session: AsyncSession, principal: Principal, notification_id: uuid.UUID
) -> None:
    row = await session.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == principal.user_id
        )
    )
    if row is None:
        raise not_found()
    if row.read_at is None:
        row.read_at = utcnow()


async def mark_all_read(session: AsyncSession, principal: Principal) -> None:
    await session.execute(
        update(Notification)
        .where(Notification.user_id == principal.user_id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )


# --- preferences ------------------------------------------------------------------------------


async def _timezone(session: AsyncSession, principal: Principal) -> str:
    name = await session.scalar(select(User.timezone).where(User.id == principal.user_id))
    return name or "Africa/Algiers"


async def preferences(session: AsyncSession, principal: Principal) -> PreferencesOut:
    row = await session.get(NotificationPreference, principal.user_id)
    devices = await session.scalar(
        select(func.count()).where(PushSubscription.user_id == principal.user_id)
    )
    at = row.reminder_local_time if row else DEFAULT_REMINDER_TIME
    return PreferencesOut(
        daily_reminder_enabled=row.daily_reminder_enabled if row else True,
        reminder_local_time=at.strftime("%H:%M"),
        timezone=await _timezone(session, principal),
        push_enabled=row.push_enabled if row else True,
        push_devices=int(devices or 0),
    )


async def save_preferences(
    session: AsyncSession, principal: Principal, body: PreferencesIn
) -> PreferencesOut:
    at = time.fromisoformat(body.reminder_local_time)
    await session.execute(
        pg_insert(NotificationPreference)
        .values(
            user_id=principal.user_id,
            daily_reminder_enabled=body.daily_reminder_enabled,
            reminder_local_time=at,
            push_enabled=body.push_enabled,
            updated_at=utcnow(),
        )
        .on_conflict_do_update(
            index_elements=["user_id"],
            set_={
                "daily_reminder_enabled": body.daily_reminder_enabled,
                "reminder_local_time": at,
                "push_enabled": body.push_enabled,
                "updated_at": utcnow(),
            },
        )
    )
    return await preferences(session, principal)


# --- push subscriptions -----------------------------------------------------------------------


def public_key() -> PublicKeyOut:
    keys = webpush.VapidKeys.from_settings(*_vapid())
    return PublicKeyOut(public_key=keys.public_key if keys else None)


async def subscribe(session: AsyncSession, principal: Principal, body: SubscriptionIn) -> None:
    if webpush.VapidKeys.from_settings(*_vapid()) is None:
        raise AppError(
            503,
            "push_unavailable",
            "Les notifications push ne sont pas configurées sur ce serveur.",
        )
    if not webpush.endpoint_allowed(body.endpoint):
        # Only the browsers' own push services: the server never posts to an arbitrary URL.
        raise AppError(422, "push_endpoint_refused", "Service de notification non reconnu.")
    try:
        webpush.b64url_decode(body.keys.p256dh)
        webpush.b64url_decode(body.keys.auth)
    except ValueError as exc:
        raise AppError(422, "validation_error", "Clés d'abonnement illisibles.") from exc
    await hit("push_subscribe", str(principal.user_id), limit=30, window_seconds=3600)
    # The endpoint identifies one browser profile: the last account to subscribe it owns it.
    await session.execute(
        text("SELECT release_push_endpoint(:endpoint)"), {"endpoint": body.endpoint}
    )
    await session.execute(
        pg_insert(PushSubscription)
        .values(
            id=uuid7(),
            user_id=principal.user_id,
            endpoint=body.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
            user_agent=body.user_agent,
            created_at=utcnow(),
            failure_count=0,
        )
        .on_conflict_do_update(
            index_elements=["endpoint"],
            set_={"p256dh": body.keys.p256dh, "auth": body.keys.auth, "failure_count": 0},
            where=PushSubscription.user_id == principal.user_id,
        )
    )
    ids = (
        await session.scalars(
            select(PushSubscription.id)
            .where(PushSubscription.user_id == principal.user_id)
            .order_by(PushSubscription.created_at.desc(), PushSubscription.id.desc())
        )
    ).all()
    for stale in ids[MAX_SUBSCRIPTIONS:]:
        row = await session.get(PushSubscription, stale)
        if row is not None:
            await session.delete(row)


async def unsubscribe(session: AsyncSession, principal: Principal, body: EndpointIn) -> None:
    row = await session.scalar(
        select(PushSubscription).where(
            PushSubscription.endpoint == body.endpoint,
            PushSubscription.user_id == principal.user_id,
        )
    )
    if row is not None:  # idempotent: logging out twice is fine
        await session.delete(row)
