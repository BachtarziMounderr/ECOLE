"""Write side of the memory (Phase 9): notions met by a learner and their review events.

The SRS state of a learner x notion is a projection of its append-only review events, replayed
by the pure engine (`app.domain.srs`) with the parameters in force (SRS_ALGORITHM §4, §8). The
other modules (Parcours 1 answers, later Parcours 2 and offline sync) only call this module;
none of them writes `learner_notions` or `review_events` directly.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.domain.srs import (
    DEFAULT_CONFIG,
    CardState,
    ExerciseType,
    NotionSignal,
    Outcome,
    ReviewInput,
    ReviewSource,
    SelfRating,
    SrsConfig,
    Status,
    derive_grade,
    new_card_state,
    outcome_for_grade,
    replay,
)
from app.modules.content.models import ContentScope, Notion, NotionKind
from app.modules.content.notions import normalized_key
from app.modules.memory.models import (
    STATE_VERSION_SEQ,
    LearnerErrorStat,
    LearnerNotion,
    LearningPath,
    NotionLapse,
    NotionSource,
    NotionStatus,
    ReviewEvent,
    ReviewEventSource,
    SourceType,
)
from app.modules.platform.settings_store import load_pedagogy_settings

PAST_BOUND = timedelta(days=30)
FUTURE_BOUND = timedelta(minutes=5)
MAX_CORRECTION_NOTIONS = 3  # personal notions created from one corrected answer
ERROR_RATIO = 0.5  # a Parcours 1 answer below this counts as an error on its notions


async def srs_config(session: AsyncSession) -> SrsConfig:
    """Engine parameters in force (daily limits from platform settings)."""
    settings = await load_pedagogy_settings(session)
    return replace(
        DEFAULT_CONFIG,
        daily_new_limit=settings.srs_daily_new_limit,
        daily_review_limit=settings.srs_daily_review_limit,
    )


# --- state <-> row ----------------------------------------------------------------------------


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def card_state(row: LearnerNotion) -> CardState:
    """The engine state stored in a row (the inverse of `store`)."""
    extra = row.engine_state or {}
    outcome = extra.get("last_event_outcome")
    status = Status(row.status.value)
    if status is Status.SUSPENDED:
        status = Status(extra.get("status_before_suspension", Status.NEW.value))
    return CardState(
        easiness=row.easiness,
        interval_days=row.interval_days,
        repetitions=row.repetitions,
        lapses=row.lapses,
        error_count=row.error_count,
        recent_errors=tuple(datetime.fromisoformat(v) for v in extra.get("recent_errors", [])),
        recent_lapses=tuple(datetime.fromisoformat(v) for v in extra.get("recent_lapses", [])),
        status=status,
        due_at=row.due_at,
        last_reviewed_at=row.last_reviewed_at,
        last_event_outcome=Outcome(outcome) if outcome else None,
        consecutive_successes=int(extra.get("consecutive_successes", 0)),
        first_seen_at=row.first_seen_at,
    )


def store(row: LearnerNotion, state: CardState) -> None:
    row.easiness = state.easiness
    row.interval_days = state.interval_days
    row.repetitions = state.repetitions
    row.lapses = state.lapses
    row.error_count = state.error_count
    row.due_at = state.due_at
    row.last_reviewed_at = state.last_reviewed_at
    row.engine_state = {
        "recent_errors": [_iso(v) for v in state.recent_errors],
        "recent_lapses": [_iso(v) for v in state.recent_lapses],
        "last_event_outcome": state.last_event_outcome.value if state.last_event_outcome else None,
        "consecutive_successes": state.consecutive_successes,
        "status_before_suspension": state.status.value,
    }
    row.status = (
        NotionStatus.SUSPENDED if row.suspended_at is not None else NotionStatus(state.status)
    )
    row.state_version = STATE_VERSION_SEQ.next_value()


# --- notions met ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Encounter:
    """Where a learner met notions: the provenance recorded in `notion_sources`."""

    source_type: SourceType
    source_id: uuid.UUID
    path: LearningPath
    school_id: uuid.UUID | None
    label: str | None


async def meet(
    session: AsyncSession, user_id: uuid.UUID, notion: Notion, encounter: Encounter
) -> LearnerNotion:
    """The learner x notion row (created `new` on first encounter) plus its provenance.
    One notion met in several places stays one row with several sources (DEC-024)."""
    now = utcnow()
    state = new_card_state(now, notion.base_difficulty)
    row_id = uuid7()
    await session.execute(
        insert(LearnerNotion)
        .values(
            id=row_id,
            user_id=user_id,
            notion_id=notion.id,
            language_code=notion.language_code,
            status=NotionStatus.NEW,
            easiness=state.easiness,
            interval_days=0.0,
            repetitions=0,
            lapses=0,
            error_count=0,
            due_at=state.due_at,
            first_seen_at=now,
            engine_state={},
        )
        .on_conflict_do_nothing(index_elements=["user_id", "notion_id"])
    )
    row = await session.scalar(
        select(LearnerNotion)
        .where(LearnerNotion.user_id == user_id, LearnerNotion.notion_id == notion.id)
        .execution_options(populate_existing=True)
    )
    assert row is not None
    await session.execute(
        insert(NotionSource)
        .values(
            id=uuid7(),
            learner_notion_id=row.id,
            user_id=user_id,
            source_type=encounter.source_type,
            source_id=encounter.source_id,
            path=encounter.path,
            school_id=encounter.school_id,
            label=(encounter.label or "")[:200] or None,
            created_at=now,
        )
        .on_conflict_do_nothing(index_elements=["learner_notion_id", "source_type", "source_id"])
    )
    return row


async def personal_notion(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    language_code: str,
    kind: NotionKind,
    front: str,
    back: str,
    explanation: str | None,
) -> Notion:
    """A notion of the learner's own (corrections, Parcours 2): never visible to staff."""
    key = normalized_key(front)
    existing = await session.scalar(
        select(Notion).where(
            Notion.language_code == language_code,
            Notion.scope == ContentScope.GLOBAL,
            Notion.school_id.is_(None),
            Notion.owner_id == user_id,
            Notion.normalized_key == key,
        )
    )
    if existing is not None:
        return existing
    notion = Notion(
        id=uuid7(),
        language_code=language_code,
        kind=kind,
        normalized_key=key,
        scope=ContentScope.GLOBAL,
        school_id=None,
        owner_id=user_id,
        front=front[:200],
        back=back[:300],
        explanation=explanation or None,
        examples=[],
        base_difficulty=3,
        created_by=user_id,
    )
    session.add(notion)
    await session.flush()
    return notion


async def record_error(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    notion: Notion,
    path: LearningPath,
    sample_at: datetime,
) -> None:
    """One more occurrence of an error on a notion (AI_ARCHITECTURE §10)."""
    # INSERT .. ON CONFLICT: two concurrent first errors (offline replays) do not collide.
    await session.execute(
        insert(LearnerErrorStat)
        .values(
            id=uuid7(),
            user_id=user_id,
            notion_id=notion.id,
            language_code=notion.language_code,
            path=path.value,
            occurrences=0,
            recent=[],
            last_occurred_at=sample_at,
        )
        .on_conflict_do_nothing(index_elements=["user_id", "notion_id", "path"])
    )
    stat = await session.scalar(
        select(LearnerErrorStat)
        .where(
            LearnerErrorStat.user_id == user_id,
            LearnerErrorStat.notion_id == notion.id,
            LearnerErrorStat.path == path.value,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    assert stat is not None
    since = sample_at.timestamp() - 30 * 86400
    recent = [t for t in stat.recent if datetime.fromisoformat(t).timestamp() >= since]
    stat.recent = [*recent[-19:], sample_at.isoformat()]
    stat.occurrences += 1
    stat.last_occurred_at = sample_at


# --- review events ----------------------------------------------------------------------------


def bound_reviewed_at(value: datetime | None, received_at: datetime) -> tuple[datetime, bool]:
    """Client clock bounded to [received - 30 d, received + 5 min] (SRS_ALGORITHM §8)."""
    if value is None:
        return received_at, False
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    if value > received_at + FUTURE_BOUND:
        return received_at + FUTURE_BOUND, True
    if value < received_at - PAST_BOUND:
        return received_at - PAST_BOUND, True
    return value, False


def review_input(event: ReviewEvent) -> ReviewInput:
    return ReviewInput(
        event_id=str(event.id),
        reviewed_at=event.reviewed_at,
        source=ReviewSource(event.source.value),
        exercise_type=ExerciseType(event.exercise_type) if event.exercise_type else None,
        correct=event.correct,
        partial_score=event.partial_score,
        response_time_ms=event.response_time_ms,
        hint_used=event.hint_used,
        self_rating=SelfRating(event.self_rating) if event.self_rating else None,
        signal=NotionSignal(event.signal) if event.signal else None,
    )


async def history(session: AsyncSession, row: LearnerNotion) -> list[ReviewEvent]:
    events = await session.scalars(
        select(ReviewEvent)
        .where(ReviewEvent.learner_notion_id == row.id)
        .order_by(ReviewEvent.reviewed_at, ReviewEvent.id)
    )
    return list(events.all())


async def initial_state(
    session: AsyncSession, row: LearnerNotion, config: SrsConfig, first: datetime | None
) -> CardState:
    notion = await session.get(Notion, row.notion_id)
    difficulty = notion.base_difficulty if notion is not None else 3
    seen = min(row.first_seen_at, first) if first is not None else row.first_seen_at
    return new_card_state(seen, max(1, min(5, difficulty)), config)


async def project(session: AsyncSession, row: LearnerNotion, config: SrsConfig) -> CardState:
    """Full replay of the notion's events (order-independent, idempotent: DEC-039)."""
    events = await history(session, row)
    start = await initial_state(session, row, config, events[0].reviewed_at if events else None)
    state = replay(start, [review_input(e) for e in events], config, fuzz_seed=str(row.id))
    row.first_seen_at = state.first_seen_at
    store(row, state)
    await session.flush()
    return state


async def record(
    session: AsyncSession,
    row: LearnerNotion,
    review: ReviewInput,
    *,
    config: SrsConfig,
    device_id: str | None = None,
    clock_adjusted: bool = False,
) -> bool:
    """Append one review event and reproject. False when the event id was already recorded."""
    grade = derive_grade(review, config)
    inserted = await session.scalar(
        insert(ReviewEvent)
        .values(
            id=uuid.UUID(review.event_id),
            user_id=row.user_id,
            learner_notion_id=row.id,
            source=ReviewEventSource(review.source.value),
            exercise_type=review.exercise_type.value if review.exercise_type else None,
            correct=review.correct,
            partial_score=review.partial_score,
            response_time_ms=review.response_time_ms,
            hint_used=review.hint_used,
            self_rating=review.self_rating.value if review.self_rating else None,
            signal=review.signal.value if review.signal else None,
            grade=grade,
            outcome=outcome_for_grade(grade).value,
            reviewed_at=review.reviewed_at,
            received_at=utcnow(),
            clock_adjusted=clock_adjusted,
            device_id=device_id,
        )
        .on_conflict_do_nothing(index_elements=["id"])
        .returning(ReviewEvent.id)
    )
    if inserted is None:
        return False
    lapses = row.lapses
    await project(session, row, config)
    if row.lapses > lapses:  # this review made a learned notion fall back (§32)
        await session.execute(
            insert(NotionLapse)
            .values(
                id=uuid7(),
                user_id=row.user_id,
                learner_notion_id=row.id,
                review_event_id=inserted,
                occurred_at=review.reviewed_at,
            )
            .on_conflict_do_nothing(index_elements=["review_event_id"])
        )
    return True


# --- Parcours 1 signals -----------------------------------------------------------------------


def exercise_review(
    kind: str,
    ratio: float,
    *,
    reviewed_at: datetime,
    response_time_ms: int | None,
    hint_used: bool,
) -> ReviewInput:
    """The review signal of one graded answer (SRS_ALGORITHM §5.1-§5.3)."""
    event_id = str(uuid7())
    if kind == ExerciseType.FLASHCARD.value:
        return ReviewInput(
            event_id=event_id,
            reviewed_at=reviewed_at,
            source=ReviewSource.LESSON,
            exercise_type=ExerciseType.FLASHCARD,
            self_rating=SelfRating.GOOD if ratio >= 1.0 else SelfRating.AGAIN,
            hint_used=hint_used,
        )
    if kind == ExerciseType.FREE_TEXT.value:
        signal = (
            NotionSignal.CORRECT
            if ratio >= 0.7
            else NotionSignal.LESS_NATURAL
            if ratio >= 0.5
            else NotionSignal.ERROR
        )
        return ReviewInput(
            event_id=event_id,
            reviewed_at=reviewed_at,
            source=ReviewSource.CORRECTION,
            exercise_type=ExerciseType.FREE_TEXT,
            signal=signal,
        )
    exercise_type = ExerciseType(kind) if kind in DEFAULT_CONFIG.timing else ExerciseType.MCQ
    return ReviewInput(
        event_id=event_id,
        reviewed_at=reviewed_at,
        source=ReviewSource.LESSON,
        exercise_type=exercise_type,
        correct=ratio >= 1.0,
        partial_score=ratio,
        response_time_ms=response_time_ms,
        hint_used=hint_used,
    )


async def record_answer(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    notions: list[Notion],
    encounter: Encounter,
    kind: str,
    ratio: float,
    reviewed_at: datetime,
    response_time_ms: int | None = None,
    hint_used: bool = False,
    training: bool = False,
    config: SrsConfig | None = None,
) -> None:
    """One graded answer: every notion it trains is met and gets a review event."""
    if not notions:
        return
    config = config or await srs_config(session)
    for notion in notions:
        row = await meet(session, user_id, notion, encounter)
        review = exercise_review(
            kind,
            ratio,
            reviewed_at=reviewed_at,
            response_time_ms=response_time_ms,
            hint_used=hint_used,
        )
        if training and review.source is ReviewSource.LESSON:
            review = replace(review, source=ReviewSource.TRAINING)
        await record(session, row, review, config=config)
        if ratio < ERROR_RATIO:
            await record_error(
                session, user_id=user_id, notion=notion, path=encounter.path, sample_at=reviewed_at
            )


async def record_corrections(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    language_code: str,
    feedback: dict[str, Any] | None,
    encounter: Encounter,
    reviewed_at: datetime,
    config: SrsConfig | None = None,
) -> None:
    """Errors and less natural phrasings found in a corrected free text become personal
    notions to review (REQ-SRS-015). Only the schema-validated fields are used."""
    corrections = list((feedback or {}).get("corrections") or [])[:MAX_CORRECTION_NOTIONS]
    if not corrections:
        return
    config = config or await srs_config(session)
    for item in corrections:
        original = str(item.get("original", "")).strip()
        corrected = str(item.get("corrected", "")).strip()
        if not original or not corrected or original == corrected:
            continue
        less_natural = item.get("category") == "less_natural"
        notion = await personal_notion(
            session,
            user_id=user_id,
            language_code=language_code,
            kind=NotionKind.NATURAL_PHRASING if less_natural else NotionKind.ERROR_PATTERN,
            front=corrected,
            back=f"« {original} » → « {corrected} »",
            explanation=str(item.get("explanation_fr", "")).strip()[:500] or None,
        )
        row = await meet(session, user_id, notion, encounter)
        await record(
            session,
            row,
            ReviewInput(
                event_id=str(uuid7()),
                reviewed_at=reviewed_at,
                source=ReviewSource.CORRECTION,
                exercise_type=ExerciseType.FREE_TEXT,
                signal=NotionSignal.LESS_NATURAL if less_natural else NotionSignal.ERROR,
            ),
            config=config,
        )
        if not less_natural:
            await record_error(
                session, user_id=user_id, notion=notion, path=encounter.path, sample_at=reviewed_at
            )


async def meet_all(
    session: AsyncSession, user_id: uuid.UUID, notions: list[Notion], encounter: Encounter
) -> None:
    for notion in notions:
        await meet(session, user_id, notion, encounter)
