"""Offline mode (§34, OFFLINE_SYNC, DEC-039, DEC-076): the download package and the replay of
events recorded without a connection.

The server stays the authority. The package carries what the learner may already see online
(their cards, the text of their unlocked lessons, the practice exercises those lessons show) and
never an answer key: the expected answer is included only where the online correction would show
it (not for an exercise that also counts in the lesson's assessment before the lesson is
validated, DEC-069). Offline answers are graded again by the server at sync, from the keys in
the database; the client never sends a grade, an interval or a verdict.
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.rate_limit import hit
from app.domain.presentation import correct_answer
from app.domain.srs import SelfRating
from app.modules.content import learner as content
from app.modules.content.models import BlockKind, Exercise, LessonBlock
from app.modules.content.schemas import BlockOut
from app.modules.learning import practice
from app.modules.learning.models import ExerciseAttempt, LessonStatus
from app.modules.memory import engine
from app.modules.memory import service as memory
from app.modules.memory.models import LearnerNotion, NotionStatus

PACKAGE_VERSION = 1
PACKAGE_DAYS = 7
MAX_LESSONS = 30
MAX_EXERCISES = 150
VALIDATED_KEPT = 3  # last validated lessons of a course kept for revision
OFFLINE_TYPES = frozenset(
    {"mcq", "listening_mcq", "fill_blank", "matching", "ordering", "short_answer"}
)
TEXT_BLOCKS = (BlockKind.TEXT, BlockKind.EXAMPLE, BlockKind.VOCABULARY_LIST)
MAX_EVENTS = 500
ANSWERS_PER_DAY = 1500  # replayed exercise answers per learner and day, far above real use
EVENTS_PER_HOUR = 5000  # events per learner and hour across all sync requests
CHANGES_PAGE = 500

# --- package schemas --------------------------------------------------------------------------


class OfflineExercise(BaseModel):
    id: uuid.UUID
    lesson_id: uuid.UUID
    position: int
    type: str
    skill: str
    prompt: dict[str, Any]  # as presented online (shuffled where order would reveal it)
    # Shown after an offline answer; None when online practice would not show it either.
    expected: dict[str, Any] | None
    explanation: str | None


class OfflineLesson(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    title: str
    objective: str
    status: str
    blocks: list[BlockOut]
    exercises: list[OfflineExercise]


class OfflinePackage(BaseModel):
    package_version: int
    language_code: str
    generated_at: datetime
    expires_at: datetime
    state_cursor: int  # highest state_version included: start of /sync/changes
    daily_new_limit: int
    cards: list[memory.CardOut]
    lessons: list[OfflineLesson]


# --- sync schemas -----------------------------------------------------------------------------


class ReviewPayload(BaseModel):
    learner_notion_id: uuid.UUID
    self_rating: SelfRating
    response_time_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    hint_used: bool = False


class AnswerPayload(BaseModel):
    exercise_id: uuid.UUID
    answer: dict[str, Any]
    response_time_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    hint_used: bool = False


class SyncEvent(BaseModel):
    client_event_id: uuid.UUID
    type: Literal["review", "exercise_answer"]
    occurred_at: datetime  # device time already corrected by the client's clock offset
    payload: dict[str, Any]


class SyncIn(BaseModel):
    device_id: str = Field(min_length=1, max_length=64)
    events: list[SyncEvent] = Field(max_length=MAX_EVENTS)


class Verdict(BaseModel):
    is_correct: bool
    score: float
    expected: dict[str, Any] | None
    explanation: str | None


class SyncResult(BaseModel):
    client_event_id: uuid.UUID
    status: Literal["accepted", "duplicate", "rejected"]
    error_code: str | None = None
    verdict: Verdict | None = None  # server grading of an offline exercise answer


class SyncOut(BaseModel):
    server_time: datetime
    results: list[SyncResult]


class NotionChange(BaseModel):
    learner_notion_id: uuid.UUID
    language_code: str
    status: NotionStatus
    due_at: datetime | None
    suspended: bool
    state_version: int


class ChangesOut(BaseModel):
    server_time: datetime
    notions: list[NotionChange]
    next_cursor: int
    has_more: bool


# --- package ----------------------------------------------------------------------------------


async def _cards(
    session: AsyncSession, principal: Principal, code: str, until: datetime, new_limit: int
) -> list[memory.CardOut]:
    rows = await memory._rows(session, principal, code)
    active = [(r, n) for r, n in rows if r.suspended_at is None]
    due = [
        (r, n)
        for r, n in active
        if r.status not in (NotionStatus.NEW, NotionStatus.SUSPENDED)
        and r.due_at is not None
        and r.due_at <= until
    ]
    new = sorted(
        ((r, n) for r, n in active if r.status == NotionStatus.NEW),
        key=lambda item: (item[0].first_seen_at, item[0].id),
    )[:new_limit]
    chosen = sorted(due, key=lambda item: item[0].due_at or until) + new
    sources = await memory._sources(session, [r.id for r, _ in chosen])
    return [memory._card(r, n, sources.get(r.id, [])) for r, n in chosen]


async def _lessons(session: AsyncSession, principal: Principal, code: str) -> list[OfflineLesson]:
    rng = random.SystemRandom()
    out: list[OfflineLesson] = []
    exercises_left = MAX_EXERCISES
    for course, _school_id, _name in await content._visible_courses(session, principal):
        if course.language_code != code:
            continue
        lessons = await content._published_lessons(session, course.id)
        unlocked = await content._unlocked(session, principal, course, lessons)
        progress = await content._progress(session, principal, [x.id for x in lessons])
        open_now = [x for x in lessons if x.id in unlocked]
        validated = [
            x
            for x in open_now
            if (row := progress.get(x.id)) is not None and row.status == LessonStatus.VALIDATED
        ]
        kept = [x for x in open_now if x not in validated] + validated[-VALIDATED_KEPT:]
        for lesson in sorted(kept, key=lambda x: (x.position, x.id)):
            if len(out) >= MAX_LESSONS:
                return out
            blocks = (
                await session.scalars(
                    select(LessonBlock)
                    .where(LessonBlock.lesson_id == lesson.id, LessonBlock.kind.in_(TEXT_BLOCKS))
                    .order_by(LessonBlock.position, LessonBlock.id)
                )
            ).all()
            sets = content.exercise_sets(await content.published_exercises(session, lesson.id))
            assessed = {e.id for e in sets.assessment}
            row = progress.get(lesson.id)
            lesson_validated = row is not None and row.status == LessonStatus.VALIDATED
            exercises: list[OfflineExercise] = []
            for index, exercise in enumerate(sets.practice):
                if exercise.type.value not in OFFLINE_TYPES or exercises_left <= 0:
                    continue
                reveal = exercise.id not in assessed or lesson_validated
                presented = content.learner_exercise(exercise, index, rng)
                exercises.append(
                    OfflineExercise(
                        id=exercise.id,
                        lesson_id=lesson.id,
                        position=index,
                        type=presented.type,
                        skill=presented.skill,
                        prompt=presented.prompt,
                        expected=(
                            correct_answer(
                                exercise.type.value, exercise.prompt, exercise.answer_key
                            )
                            if reveal
                            else None
                        ),
                        explanation=(
                            practice._key_explanation(exercise.answer_key) if reveal else None
                        ),
                    )
                )
                exercises_left -= 1
            out.append(
                OfflineLesson(
                    id=lesson.id,
                    course_id=course.id,
                    course_title=course.title,
                    title=lesson.title,
                    objective=lesson.objective,
                    status=content._state(True, row),
                    blocks=[
                        BlockOut(
                            id=b.id,
                            lesson_id=b.lesson_id,
                            position=b.position,
                            kind=b.kind,
                            body=b.body,
                        )
                        for b in blocks
                    ],
                    exercises=exercises,
                )
            )
    return out


async def package(session: AsyncSession, principal: Principal, code: str) -> OfflinePackage:
    await memory._language(session, principal, code)
    config = await engine.srs_config(session)
    now = utcnow()
    cursor = await session.scalar(
        select(func.max(LearnerNotion.state_version)).where(
            LearnerNotion.user_id == principal.user_id
        )
    )
    return OfflinePackage(
        package_version=PACKAGE_VERSION,
        language_code=code,
        generated_at=now,
        expires_at=now + timedelta(days=PACKAGE_DAYS),
        state_cursor=int(cursor or 0),
        daily_new_limit=config.daily_new_limit,
        cards=await _cards(
            session,
            principal,
            code,
            now + timedelta(days=PACKAGE_DAYS),
            config.daily_new_limit * PACKAGE_DAYS,
        ),
        lessons=await _lessons(session, principal, code),
    )


# --- sync -------------------------------------------------------------------------------------


def _bounded(occurred_at: datetime, now: datetime) -> datetime:
    return engine.bound_reviewed_at(occurred_at, now)[0]


async def _review(
    session: AsyncSession, principal: Principal, event: SyncEvent, device_id: str, now: datetime
) -> SyncResult:
    payload = ReviewPayload.model_validate(event.payload)
    out = await memory.review(
        session,
        principal,
        memory.ReviewIn(
            learner_notion_id=payload.learner_notion_id,
            self_rating=payload.self_rating,
            response_time_ms=payload.response_time_ms,
            hint_used=payload.hint_used,
            reviewed_at=_bounded(event.occurred_at, now),
            client_event_id=event.client_event_id,
            device_id=device_id,
        ),
    )
    return SyncResult(
        client_event_id=event.client_event_id,
        status="duplicate" if out.duplicate else "accepted",
    )


async def _answer(
    session: AsyncSession, principal: Principal, event: SyncEvent, now: datetime
) -> SyncResult:
    payload = AnswerPayload.model_validate(event.payload)
    previous = await session.scalar(
        select(ExerciseAttempt.id).where(
            ExerciseAttempt.client_event_id == event.client_event_id,
            ExerciseAttempt.user_id == principal.user_id,
        )
    )
    exercise = await session.get(Exercise, payload.exercise_id)
    if exercise is None or exercise.lesson_id is None:
        raise AppError(404, "access_revoked")
    try:
        # Access first: a locked lesson never reveals anything about its exercises.
        await content.open_lesson(session, principal, exercise.lesson_id)
    except AppError as exc:
        if exc.status in (404, 423):
            raise AppError(exc.status, "access_revoked") from exc
        raise
    if exercise.type.value not in OFFLINE_TYPES:
        # Free texts need the AI: never graded from an offline queue (§34).
        raise AppError(422, "needs_connection")
    if previous is None:
        # Daily grading budget for replayed answers (abuse guard, like REVIEWS_PER_DAY).
        await hit(
            "offline_answers", str(principal.user_id), limit=ANSWERS_PER_DAY, window_seconds=86400
        )
    try:
        result = await practice.answer_exercise(
            session,
            principal,
            payload.exercise_id,
            practice.AnswerIn(
                answer=payload.answer,
                response_time_ms=payload.response_time_ms,
                hint_used=payload.hint_used,
                context="offline_practice",
                client_event_id=event.client_event_id,
                answered_at=_bounded(event.occurred_at, now),
            ),
        )
    except AppError as exc:
        if exc.status in (404, 423):  # the lesson or course is no longer open to the learner
            raise AppError(exc.status, "access_revoked") from exc
        raise
    return SyncResult(
        client_event_id=event.client_event_id,
        status="duplicate" if previous is not None else "accepted",
        verdict=Verdict(
            is_correct=result.is_correct,
            score=result.score,
            expected=result.correct_answer,
            explanation=result.explanation,
        ),
    )


async def sync(session: AsyncSession, principal: Principal, body: SyncIn) -> SyncOut:
    """Each event in its own savepoint: one rejected event never undoes the others. Events are
    applied in device-time order; an event older than the last one applied to a notion triggers
    a full replay of that notion (engine.record), so arrival order never changes the result."""
    now = utcnow()
    results: dict[uuid.UUID, SyncResult] = {}
    for event in sorted(body.events, key=lambda e: (e.occurred_at, e.client_event_id)):
        if event.client_event_id in results:
            continue
        try:
            async with session.begin_nested():
                if event.type == "review":
                    result = await _review(session, principal, event, body.device_id, now)
                else:
                    result = await _answer(session, principal, event, now)
        except ValidationError:
            result = SyncResult(
                client_event_id=event.client_event_id, status="rejected", error_code="invalid_event"
            )
        except IntegrityError:  # the id is already used by another account
            result = SyncResult(
                client_event_id=event.client_event_id,
                status="rejected",
                error_code="duplicate_event",
            )
        except AppError as exc:
            if exc.status == 429:
                raise  # nothing is lost: the client retries the whole batch later
            result = SyncResult(
                client_event_id=event.client_event_id, status="rejected", error_code=exc.code
            )
        results[event.client_event_id] = result
    return SyncOut(
        server_time=utcnow(),
        results=[results[e.client_event_id] for e in body.events if e.client_event_id in results],
    )


async def changes(
    session: AsyncSession, principal: Principal, since: int, language: str | None
) -> ChangesOut:
    query = select(LearnerNotion).where(
        LearnerNotion.user_id == principal.user_id, LearnerNotion.state_version > since
    )
    if language is not None:
        query = query.where(LearnerNotion.language_code == language)
    rows = list(
        (
            await session.scalars(
                query.order_by(LearnerNotion.state_version).limit(CHANGES_PAGE + 1)
            )
        ).all()
    )
    page = rows[:CHANGES_PAGE]
    return ChangesOut(
        server_time=utcnow(),
        notions=[
            NotionChange(
                learner_notion_id=r.id,
                language_code=r.language_code,
                status=r.status,
                due_at=r.due_at,
                suspended=r.suspended_at is not None,
                state_version=r.state_version,
            )
            for r in page
        ],
        next_cursor=page[-1].state_version if page else since,
        has_more=len(rows) > CHANGES_PAGE,
    )
