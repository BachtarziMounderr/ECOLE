"""Memorisation for the learner (Phase 9, API_SPEC §3.15; REQ-SRS-*).

Everything is scoped to the requesting learner (owner RLS plus explicit `user_id` filters) and
to one of their languages: an unknown language or another learner's notion is a 404.
"""

import math
import uuid
from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError, not_found
from app.core.pagination import Page, decode_cursor, page_of
from app.core.rate_limit import hit
from app.domain.srs import (
    ExerciseType,
    QueueCandidate,
    ReviewInput,
    ReviewSource,
    SelfRating,
    Status,
    average_retention,
    average_retention_curve,
    build_daily_queue,
    planned_retention_curve,
    recompute_status,
    replay_history,
    sawtooth_curve,
)
from app.modules.content.models import Notion, NotionKind
from app.modules.identity.models import User
from app.modules.learning.models import LearnerLanguage
from app.modules.memory import engine
from app.modules.memory.models import (
    LearnerNotion,
    NotionSource,
    NotionStatus,
    ReviewEvent,
    ReviewEventSource,
)
from app.modules.platform.settings_store import load_pedagogy_settings

CURVE_DAYS = 30
UPCOMING_DAYS = 14
REVIEWS_PER_DAY = 1500  # abuse guard on flashcard reviews, far above any real session

# --- schemas ----------------------------------------------------------------------------------


class SourceOut(BaseModel):
    source_type: str
    path: str
    label: str | None


class CardOut(BaseModel):
    learner_notion_id: uuid.UUID
    language_code: str
    kind: NotionKind
    front: str
    back: str
    explanation: str | None
    examples: list[str]
    status: NotionStatus
    due_at: datetime | None
    interval_days: float
    is_new: bool
    personal: bool  # from a correction or a conversation, not from a course
    sources: list[SourceOut]


class StatusCounts(BaseModel):
    new: int = 0
    learning: int = 0
    review: int = 0
    mastered: int = 0
    fragile: int = 0
    suspended: int = 0


class DueOut(BaseModel):
    language_code: str
    due_count: int  # reviews due today (before the end of the learner's local day)
    new_count: int  # new notions offered today (daily limit applied)
    total: int
    counts: StatusCounts
    next_due_at: datetime | None
    cards: list[CardOut]  # today's session order: 1 new card every 4 reviews


class ReviewIn(BaseModel):
    learner_notion_id: uuid.UUID
    self_rating: SelfRating
    response_time_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    hint_used: bool = False
    reviewed_at: datetime | None = None
    client_event_id: uuid.UUID
    device_id: str | None = Field(default=None, max_length=64)


class NotionStateOut(BaseModel):
    learner_notion_id: uuid.UUID
    status: NotionStatus
    due_at: datetime | None
    interval_days: float
    easiness: float
    repetitions: int
    lapses: int
    state_version: int


class ReviewOut(BaseModel):
    duplicate: bool
    grade: int
    learner_notion: NotionStateOut


class EventOut(BaseModel):
    reviewed_at: datetime
    source: ReviewEventSource
    grade: int
    outcome: str


class CurvePoint(BaseModel):
    date: date
    retention: float


class NotionDetailOut(BaseModel):
    card: CardOut
    state: NotionStateOut
    first_seen_at: datetime
    last_reviewed_at: datetime | None
    error_count: int
    history: list[EventOut]
    curve: list[CurvePoint]  # sawtooth: estimated retention per day, past and next 30 days


class StatusPatch(BaseModel):
    status: Literal["suspended", "active"]


class ForecastPoint(BaseModel):
    date: date
    if_you_review: float
    if_you_stop: float


class DayCount(BaseModel):
    date: date
    count: int


class CurveOut(BaseModel):
    language_code: str
    tracked: int  # notions with at least one review (learning, review, mastered, fragile)
    retention_now: float | None
    forecast: list[ForecastPoint]
    upcoming: list[DayCount]  # reviews falling due on each of the next 14 local days
    reviews: list[DayCount]  # reviews done on each of the last 30 local days


# --- helpers ----------------------------------------------------------------------------------


async def _language(session: AsyncSession, principal: Principal, code: str) -> LearnerLanguage:
    row = await session.scalar(
        select(LearnerLanguage).where(
            LearnerLanguage.user_id == principal.user_id, LearnerLanguage.language_code == code
        )
    )
    if row is None:
        raise not_found()
    return row


async def _zone(session: AsyncSession, principal: Principal) -> ZoneInfo:
    name = await session.scalar(select(User.timezone).where(User.id == principal.user_id))
    try:
        return ZoneInfo(name or "Africa/Algiers")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Africa/Algiers")


def _day_bounds(now: datetime, zone: ZoneInfo) -> tuple[datetime, datetime]:
    local = now.astimezone(zone).date()
    start = datetime.combine(local, time.min, tzinfo=zone)
    return start, start + timedelta(days=1)


async def _own(session: AsyncSession, principal: Principal, row_id: uuid.UUID) -> LearnerNotion:
    row = await session.scalar(
        select(LearnerNotion).where(
            LearnerNotion.id == row_id, LearnerNotion.user_id == principal.user_id
        )
    )
    if row is None:
        raise not_found()
    return row


async def _sources(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, list[SourceOut]]:
    if not ids:
        return {}
    rows = await session.scalars(
        select(NotionSource)
        .where(NotionSource.learner_notion_id.in_(ids))
        .order_by(NotionSource.created_at)
    )
    out: dict[uuid.UUID, list[SourceOut]] = {}
    for source in rows.all():
        out.setdefault(source.learner_notion_id, []).append(
            SourceOut(
                source_type=source.source_type.value, path=source.path.value, label=source.label
            )
        )
    return out


def _card(row: LearnerNotion, notion: Notion, sources: list[SourceOut]) -> CardOut:
    return CardOut(
        learner_notion_id=row.id,
        language_code=row.language_code,
        kind=notion.kind,
        front=notion.front,
        back=notion.back,
        explanation=notion.explanation,
        examples=list(notion.examples or []),
        status=row.status,
        due_at=row.due_at,
        interval_days=round(row.interval_days, 2),
        is_new=row.status == NotionStatus.NEW,
        personal=notion.owner_id is not None,
        sources=sources,
    )


def _state_out(row: LearnerNotion) -> NotionStateOut:
    return NotionStateOut(
        learner_notion_id=row.id,
        status=row.status,
        due_at=row.due_at,
        interval_days=round(row.interval_days, 2),
        easiness=round(row.easiness, 2),
        repetitions=row.repetitions,
        lapses=row.lapses,
        state_version=row.state_version,
    )


async def _rows(
    session: AsyncSession, principal: Principal, code: str
) -> list[tuple[LearnerNotion, Notion]]:
    result = await session.execute(
        select(LearnerNotion, Notion)
        .join(Notion, Notion.id == LearnerNotion.notion_id)
        .where(LearnerNotion.user_id == principal.user_id, LearnerNotion.language_code == code)
    )
    return [(row, notion) for row, notion in result.all()]


async def _new_seen_today(
    session: AsyncSession, principal: Principal, code: str, day_start: datetime
) -> int:
    """New notions introduced by a review session today: their first event ever is a flashcard
    review of today."""
    first = (
        select(ReviewEvent.source, ReviewEvent.reviewed_at)
        .join(LearnerNotion, LearnerNotion.id == ReviewEvent.learner_notion_id)
        .where(ReviewEvent.user_id == principal.user_id, LearnerNotion.language_code == code)
        .order_by(ReviewEvent.learner_notion_id, ReviewEvent.reviewed_at, ReviewEvent.id)
        .ext(distinct_on(ReviewEvent.learner_notion_id))
        .subquery()
    )
    count = await session.scalar(
        select(func.count())
        .select_from(first)
        .where(first.c.source == ReviewEventSource.FLASHCARD, first.c.reviewed_at >= day_start)
    )
    return int(count or 0)


# --- daily queue (REQ-SRS-011) ----------------------------------------------------------------


async def due(session: AsyncSession, principal: Principal, code: str, limit: int) -> DueOut:
    await _language(session, principal, code)
    config = await engine.srs_config(session)
    zone = await _zone(session, principal)
    now = utcnow()
    day_start, day_end = _day_bounds(now, zone)
    rows = await _rows(session, principal, code)
    by_id = {row.id: (row, notion) for row, notion in rows}
    lookback = (await load_pedagogy_settings(session)).bridge_lookback_days
    recent = set(
        (
            await session.scalars(
                select(NotionSource.learner_notion_id).where(
                    NotionSource.user_id == principal.user_id,
                    NotionSource.path == "school",
                    NotionSource.created_at >= now - timedelta(days=lookback),
                )
            )
        ).all()
    )
    candidates = []
    for row, _ in rows:
        if row.suspended_at is not None:
            continue
        state = recompute_status(engine.card_state(row), now, config)
        candidates.append(
            QueueCandidate(str(row.id), code, state, recent_p1_source=row.id in recent)
        )
    seen = await _new_seen_today(session, principal, code, day_start)
    queues = build_daily_queue(candidates, now, day_end, config, new_seen_today={code: seen})
    queue = queues.get(code)
    session_ids = [uuid.UUID(i) for i in queue.session] if queue else []
    chosen = session_ids[:limit]
    sources = await _sources(session, chosen)
    counts = Counter(row.status.value for row, _ in rows)
    upcoming = [
        row.due_at
        for row, _ in rows
        if row.due_at is not None
        and row.status not in (NotionStatus.NEW, NotionStatus.SUSPENDED)
        and row.due_at >= day_end
    ]
    return DueOut(
        language_code=code,
        due_count=len(queue.reviews) if queue else 0,
        new_count=len(queue.new) if queue else 0,
        total=len(rows),
        counts=StatusCounts(**counts),
        next_due_at=min(upcoming) if upcoming else None,
        cards=[_card(*by_id[i], sources.get(i, [])) for i in chosen],
    )


async def review(session: AsyncSession, principal: Principal, body: ReviewIn) -> ReviewOut:
    """A flashcard self-assessment (again / hard / good / easy → 1 / 3 / 4 / 5)."""
    row = await _own(session, principal, body.learner_notion_id)
    previous = await session.get(ReviewEvent, body.client_event_id)
    if previous is not None:
        if previous.user_id != principal.user_id:
            raise AppError(409, "duplicate_event", "Cet identifiant d'événement est déjà pris.")
        return ReviewOut(duplicate=True, grade=previous.grade, learner_notion=_state_out(row))
    if row.suspended_at is not None:
        raise AppError(409, "notion_suspended", "Cette notion est en pause : réactivez-la.")
    await hit("memory_reviews", str(principal.user_id), limit=REVIEWS_PER_DAY, window_seconds=86400)
    config = await engine.srs_config(session)
    reviewed_at, adjusted = engine.bound_reviewed_at(body.reviewed_at, utcnow())
    event = ReviewInput(
        event_id=str(body.client_event_id),
        reviewed_at=reviewed_at,
        source=ReviewSource.FLASHCARD,
        exercise_type=ExerciseType.FLASHCARD,
        self_rating=body.self_rating,
        response_time_ms=body.response_time_ms,
        hint_used=body.hint_used,
    )
    await engine.record(
        session, row, event, config=config, device_id=body.device_id, clock_adjusted=adjusted
    )
    recorded = await session.get(ReviewEvent, body.client_event_id)
    await session.refresh(row)
    return ReviewOut(
        duplicate=False,
        grade=recorded.grade if recorded else 0,
        learner_notion=_state_out(row),
    )


# --- notions (REQ-SRS-006/007/009/017) --------------------------------------------------------


async def notions(
    session: AsyncSession,
    principal: Principal,
    code: str,
    *,
    status: NotionStatus | None,
    kind: NotionKind | None,
    q: str | None,
    limit: int,
    cursor: str | None,
) -> Page[CardOut]:
    await _language(session, principal, code)
    query = (
        select(LearnerNotion, Notion)
        .join(Notion, Notion.id == LearnerNotion.notion_id)
        .where(LearnerNotion.user_id == principal.user_id, LearnerNotion.language_code == code)
    )
    if status is not None:
        query = query.where(LearnerNotion.status == status)
    if kind is not None:
        query = query.where(Notion.kind == kind)
    if q:
        pattern = f"%{q.strip().replace('%', '').replace('_', '')}%"
        query = query.where(or_(Notion.front.ilike(pattern), Notion.back.ilike(pattern)))
    after = decode_cursor(cursor)
    if after is not None:
        query = query.where(LearnerNotion.id < after)
    result = await session.execute(query.order_by(LearnerNotion.id.desc()).limit(limit + 1))
    rows = list(result.all())
    sources = await _sources(session, [row.id for row, _ in rows[:limit]])
    cards = [_card(row, notion, sources.get(row.id, [])) for row, notion in rows]
    last = rows[limit - 1][0].id if len(rows) > limit else None
    return page_of(cards, limit, last)


async def detail(session: AsyncSession, principal: Principal, row_id: uuid.UUID) -> NotionDetailOut:
    row = await _own(session, principal, row_id)
    notion = await session.get(Notion, row.notion_id)
    if notion is None:
        raise not_found()
    config = await engine.srs_config(session)
    events = await engine.history(session, row)
    zone = await _zone(session, principal)
    now = utcnow()
    curve: list[CurvePoint] = []
    if events:
        start_state = await engine.initial_state(session, row, config, events[0].reviewed_at)
        states = replay_history(
            start_state, [engine.review_input(e) for e in events], config, str(row.id)
        )
        start = datetime.combine(
            events[0].reviewed_at.astimezone(zone).date(), time(12), tzinfo=zone
        )
        end = now + timedelta(days=CURVE_DAYS)
        span = (end - start).days
        step = max(1, math.ceil(span / 120))
        points = sawtooth_curve(states, start, end, step_days=step, config=config)
        curve = [
            CurvePoint(date=p.at.astimezone(zone).date(), retention=round(p.retention, 4))
            for p in points
        ]
    sources = await _sources(session, [row.id])
    return NotionDetailOut(
        card=_card(row, notion, sources.get(row.id, [])),
        state=_state_out(row),
        first_seen_at=row.first_seen_at,
        last_reviewed_at=row.last_reviewed_at,
        error_count=row.error_count,
        history=[
            EventOut(reviewed_at=e.reviewed_at, source=e.source, grade=e.grade, outcome=e.outcome)
            for e in reversed(events)
        ],
        curve=curve,
    )


async def set_status(
    session: AsyncSession, principal: Principal, row_id: uuid.UUID, body: StatusPatch
) -> NotionStateOut:
    """Pause a notion ("je connais déjà", "ne plus réviser") or bring it back (REQ-SRS-017)."""
    row = await _own(session, principal, row_id)
    state = engine.card_state(row)
    if body.status == "suspended":
        row.suspended_at = row.suspended_at or utcnow()
    else:
        row.suspended_at = None
        state = recompute_status(state, utcnow(), await engine.srs_config(session))
    engine.store(row, state)
    await session.flush()
    await session.refresh(row)
    return _state_out(row)


# --- memory curve (REQ-SRS-012) ---------------------------------------------------------------


async def curve(session: AsyncSession, principal: Principal, code: str) -> CurveOut:
    await _language(session, principal, code)
    config = await engine.srs_config(session)
    zone = await _zone(session, principal)
    now = utcnow()
    rows = await _rows(session, principal, code)
    states = [
        recompute_status(engine.card_state(row), now, config)
        for row, _ in rows
        if row.suspended_at is None
    ]
    tracked = [s for s in states if s.status is not Status.NEW and s.last_reviewed_at]
    idle = average_retention_curve(tracked, now, CURVE_DAYS, config=config)
    planned = planned_retention_curve(tracked, now, CURVE_DAYS, config=config)
    forecast = [
        ForecastPoint(
            date=i.at.astimezone(zone).date(),
            if_you_review=round(p.retention, 4),
            if_you_stop=round(i.retention, 4),
        )
        for i, p in zip(idle, planned, strict=True)
    ]
    day_start, _ = _day_bounds(now, zone)
    upcoming_counter: Counter[date] = Counter()
    for s in tracked:
        if s.due_at is not None:
            local = max(s.due_at, day_start).astimezone(zone).date()
            upcoming_counter[local] += 1
    today = day_start.date()
    upcoming = [
        DayCount(
            date=today + timedelta(days=d), count=upcoming_counter.get(today + timedelta(days=d), 0)
        )
        for d in range(UPCOMING_DAYS)
    ]
    since = day_start - timedelta(days=CURVE_DAYS - 1)
    done = await session.scalars(
        select(ReviewEvent.reviewed_at)
        .join(LearnerNotion, LearnerNotion.id == ReviewEvent.learner_notion_id)
        .where(
            ReviewEvent.user_id == principal.user_id,
            LearnerNotion.language_code == code,
            ReviewEvent.reviewed_at >= since,
        )
    )
    done_counter = Counter(at.astimezone(zone).date() for at in done.all())
    first_day = since.astimezone(zone).date()
    reviews = [
        DayCount(
            date=first_day + timedelta(days=d),
            count=done_counter.get(first_day + timedelta(days=d), 0),
        )
        for d in range(CURVE_DAYS)
    ]
    now_value = average_retention(tracked, now, config)
    return CurveOut(
        language_code=code,
        tracked=len(tracked),
        retention_now=None if now_value is None else round(now_value, 4),
        forecast=forecast,
        upcoming=upcoming,
        reviews=reviews,
    )
