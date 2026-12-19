"""Scheduled notification work (arq crons, OFFLINE_SYNC §9.3, DEC-076).

- `daily_reminders` (every 15 min): one reminder per learner and local day, at or after their
  chosen local time (catch-up for 2 hours if the worker was down).
- `send_pushes` (every minute): delivers the queued pushes through Web Push; a subscription the
  push service reports gone (404/410), or failing 5 times in a row, is deleted.
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
import structlog
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.db import get_session_factory
from app.core.rls import set_rls_context
from app.integrations import webpush
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.learning.models import LearnerLanguage
from app.modules.memory import engine as memory_engine
from app.modules.memory.models import LearnerNotion, NotionStatus
from app.modules.notifications.models import (
    DEFAULT_REMINDER_TIME,
    Notification,
    NotificationKind,
    NotificationPreference,
    PushSubscription,
)
from app.modules.notifications.service import notify

log = structlog.get_logger()

CATCH_UP = timedelta(hours=2)
PUSH_TTL = timedelta(seconds=webpush.TTL_SECONDS)
PUSH_BATCH = 100
PUSH_CONCURRENCY = 20
PUSH_TIMEOUT = httpx.Timeout(5.0)
MAX_FAILURES = 5
DEFAULT_ZONE = "Africa/Algiers"


def _zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_ZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_ZONE)


def reminder_due(now: datetime, zone: ZoneInfo, at: time) -> bool:
    """True from the chosen local time until 2 hours later, on the learner's local day."""
    local = now.astimezone(zone)
    start = datetime.combine(local.date(), at, tzinfo=zone)
    return start <= local < start + CATCH_UP


# --- daily reminders --------------------------------------------------------------------------


async def _due_today(session: AsyncSession, user_id: uuid.UUID, day_end: datetime) -> int:
    """Reviews due before the end of the local day plus the new notions offered today, over the
    learner's active languages."""
    config = await memory_engine.srs_config(session)
    active = and_(
        LearnerLanguage.user_id == LearnerNotion.user_id,
        LearnerLanguage.language_code == LearnerNotion.language_code,
        LearnerLanguage.archived_at.is_(None),
    )
    reviews = await session.scalar(
        select(func.count())
        .select_from(LearnerNotion)
        .join(LearnerLanguage, active)
        .where(
            LearnerNotion.user_id == user_id,
            LearnerNotion.suspended_at.is_(None),
            LearnerNotion.status.not_in((NotionStatus.NEW, NotionStatus.SUSPENDED)),
            LearnerNotion.due_at < day_end,
        )
    )
    new_rows = await session.execute(
        select(LearnerNotion.language_code, func.count())
        .join(LearnerLanguage, active)
        .where(
            LearnerNotion.user_id == user_id,
            LearnerNotion.suspended_at.is_(None),
            LearnerNotion.status == NotionStatus.NEW,
        )
        .group_by(LearnerNotion.language_code)
    )
    new = sum(min(int(n), config.daily_new_limit) for _, n in new_rows.all())
    return int(reviews or 0) + new


async def _communication_language(
    session: AsyncSession, user_id: uuid.UUID, now: datetime
) -> str | None:
    """A language with Parcours 2 on and a recommended activity (bridge, DEC-028)."""
    from app.modules.communication.service import recommendation

    languages = await session.scalars(
        select(LearnerLanguage).where(
            LearnerLanguage.user_id == user_id,
            LearnerLanguage.archived_at.is_(None),
            LearnerLanguage.path_communication_enabled.is_(True),
            LearnerLanguage.level.is_not(None),
        )
    )
    for language in languages.all():
        if language.level and await recommendation(
            session, user_id, language.language_code, language.level, now
        ):
            return language.language_code
    return None


@dataclass(frozen=True)
class _Candidate:
    user_id: uuid.UUID
    zone: ZoneInfo
    at: time


async def remind(session: AsyncSession, now: datetime) -> int:
    """Creates today's reminders that are due; returns how many were created."""
    rows = await session.execute(
        select(User.id, User.timezone, NotificationPreference.reminder_local_time)
        .outerjoin(NotificationPreference, NotificationPreference.user_id == User.id)
        .where(
            User.role == UserRole.STUDENT,
            User.status == UserStatus.ACTIVE,
            User.deleted_at.is_(None),
            func.coalesce(NotificationPreference.daily_reminder_enabled, True).is_(True),
        )
    )
    candidates = [
        _Candidate(user_id, _zone(tz), at or DEFAULT_REMINDER_TIME) for user_id, tz, at in rows
    ]
    created = 0
    for c in candidates:
        if not reminder_due(now, c.zone, c.at):
            continue
        local_day = now.astimezone(c.zone).date()
        already = await session.scalar(
            select(Notification.id).where(
                Notification.user_id == c.user_id, Notification.daily_key == local_day
            )
        )
        if already is not None:
            continue
        day_end = datetime.combine(local_day + timedelta(days=1), time.min, tzinfo=c.zone)
        count = await _due_today(session, c.user_id, day_end)
        if count > 0:
            made = await notify(
                session,
                c.user_id,
                NotificationKind.DAILY_REVIEWS,
                "Vos révisions du jour sont disponibles",
                f"{count} notion{'s' if count > 1 else ''} "
                f"{'vous attendent' if count > 1 else 'vous attend'} aujourd'hui.",
                url="/app/review",
                daily_key=local_day,
            )
        else:
            lang = await _communication_language(session, c.user_id, now)
            if lang is None:
                continue
            made = await notify(
                session,
                c.user_id,
                NotificationKind.NEW_COMMUNICATION_ACTIVITY,
                "Une activité de communication vous attend",
                "Une nouvelle conversation vous est proposée pour pratiquer.",
                url=f"/app/speak?lang={lang}",
                daily_key=local_day,
            )
        created += made is not None
    return created


async def daily_reminders(_ctx: dict[str, Any]) -> int:
    async with get_session_factory()() as session, session.begin():
        await set_rls_context(session, role="system")
        return await remind(session, utcnow())


# --- push delivery ----------------------------------------------------------------------------


async def deliver(
    session: AsyncSession, client: httpx.AsyncClient, keys: webpush.VapidKeys, now: datetime
) -> int:
    """Sends the queued pushes once each; returns the number of successful deliveries."""
    pending = (
        await session.scalars(
            select(Notification)
            .where(Notification.push_pending.is_(True))
            .order_by(Notification.created_at)
            .limit(PUSH_BATCH)
            .with_for_update(skip_locked=True)
        )
    ).all()
    jobs: list[tuple[Notification, PushSubscription, dict[str, str]]] = []
    for item in pending:
        item.push_pending = False
        if item.created_at < now - PUSH_TTL:
            continue  # stale: the centre still shows it
        subscriptions = (
            await session.scalars(
                select(PushSubscription).where(PushSubscription.user_id == item.user_id)
            )
        ).all()
        url = item.data.get("url") if isinstance(item.data, dict) else None
        payload = {"title": item.title, "body": item.body, "tag": item.kind.value}
        if isinstance(url, str):
            payload["url"] = url
        jobs.extend((item, sub, payload) for sub in subscriptions)

    # Sent concurrently with a bounded fan-out and a short per-request timeout, so a slow push
    # service never keeps the row locks long enough to time the job out and resend everything.
    gate = asyncio.Semaphore(PUSH_CONCURRENCY)

    async def _send(sub: PushSubscription, payload: dict[str, str]) -> webpush.PushResult:
        async with gate:
            try:
                return await webpush.send(client, keys, sub.endpoint, sub.p256dh, sub.auth, payload)
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("push_failed", error=type(exc).__name__)
                return webpush.PushResult(status=0, gone=False)

    results = await asyncio.gather(*(_send(sub, payload) for _, sub, payload in jobs))
    delivered = 0
    for (item, sub, _), result in zip(jobs, results, strict=True):
        if result.gone:
            await session.delete(sub)
        elif 200 <= result.status < 300:
            sub.failure_count = 0
            sub.last_success_at = now
            item.sent_push_at = now
            delivered += 1
        else:
            sub.failure_count += 1
            if sub.failure_count >= MAX_FAILURES:
                await session.delete(sub)
    return delivered


async def send_pushes(_ctx: dict[str, Any]) -> int:
    settings = get_settings()
    keys = webpush.VapidKeys.from_settings(
        settings.vapid_private_key.get_secret_value(), settings.vapid_subject
    )
    if keys is None:
        return 0
    async with (
        httpx.AsyncClient(timeout=PUSH_TIMEOUT) as client,
        get_session_factory()() as session,
        session.begin(),
    ):
        await set_rls_context(session, role="system")
        return await deliver(session, client, keys, utcnow())
