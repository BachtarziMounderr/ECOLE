"""Parcours 1 for the learner (Phase 8; REQ-P1-*, DEC-020, DEC-026, DEC-069).

Answers are graded by the server only, from keys that never leave it. A lesson is validated
when an assessment reaches the pass threshold in force (platform setting, 70 % by default);
below it, the failed notions are listed and targeted reinforcement is offered. AI practice
generated on the fly is the learner's own and never counts towards validation."""

import random
import uuid
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.rate_limit import hit
from app.domain.exercises import ExerciseSpecError, validate_exercise
from app.domain.presentation import correct_answer, grade_learner, present, score_percent
from app.modules.content import documents
from app.modules.content.generation import lesson_text
from app.modules.content.learner import (
    ExerciseSets,
    LearnerExercise,
    OpenLesson,
    exercise_sets,
    learner_exercise,
    open_lesson,
    published_exercises,
)
from app.modules.content.models import (
    BlockKind,
    Document,
    Exercise,
    ExerciseNotion,
    ExerciseType,
    LessonBlock,
    Notion,
)
from app.modules.content.notions import normalized_key
from app.modules.learning import ai
from app.modules.learning.models import (
    AIPracticeItem,
    AssessmentAttempt,
    AttemptContext,
    AttemptStatus,
    ExerciseAttempt,
    LessonProgress,
    LessonStatus,
)
from app.modules.memory import engine as memory
from app.modules.memory.models import LearningPath, SourceType
from app.modules.platform.settings_store import load_pedagogy_settings, load_raw_settings
from app.modules.progress import service as progress

_rng = random.SystemRandom()
AI_PRACTICE_PER_DAY = 20  # default of platform setting `ai_practice_per_user_per_day`
CLOCK_SKEW = timedelta(minutes=5)

# --- schemas ----------------------------------------------------------------------------------


class AnswerIn(BaseModel):
    answer: dict[str, Any]
    response_time_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    hint_used: bool = False
    context: Literal["practice", "reinforcement", "offline_practice"] = "practice"
    client_event_id: uuid.UUID | None = None
    answered_at: datetime | None = None


class Feedback(BaseModel):
    """AI correction of a free text: what the learner sees."""

    on_topic: bool
    too_short: bool
    word_count: int
    criteria: list[dict[str, Any]]
    corrections: list[dict[str, Any]]
    feedback: str


class AnswerResult(BaseModel):
    exercise_id: uuid.UUID
    is_correct: bool
    score: float  # 0..1
    # None while the exercise also counts in the lesson's assessment (no assessment exercise
    # marked: every gradable one counts) and the lesson is not validated yet: the key would
    # otherwise be learned in practice before the assessment (DEC-069).
    correct_answer: dict[str, Any] | None
    explanation: str | None
    feedback: Feedback | None = None


class FailedNotion(BaseModel):
    id: uuid.UUID
    kind: str
    front: str
    back: str
    explanation: str | None


class AssessmentOut(BaseModel):
    attempt_id: uuid.UUID
    lesson_id: uuid.UUID
    pass_threshold: float
    started_at: datetime
    exercises: list[LearnerExercise]


class SubmittedAnswer(BaseModel):
    exercise_id: uuid.UUID
    answer: dict[str, Any] | None = None
    response_time_ms: int | None = Field(default=None, ge=0, le=3_600_000)


class SubmitIn(BaseModel):
    answers: list[SubmittedAnswer] = Field(max_length=100)
    client_event_id: uuid.UUID | None = None


class ItemResult(BaseModel):
    exercise_id: uuid.UUID
    is_correct: bool
    score: float
    feedback: Feedback | None = None


class SubmitResult(BaseModel):
    attempt_id: uuid.UUID
    score: float
    passed: bool
    pass_threshold: float
    lesson_status: LessonStatus
    best_score: float | None
    next_lesson_id: uuid.UUID | None  # set when this attempt unlocked it
    results: list[ItemResult]
    failed_notions: list[FailedNotion]
    reinforcement_available: bool


class ReinforcementOut(BaseModel):
    last_score: float | None
    failed_notions: list[FailedNotion]
    exercises: list[LearnerExercise]


class AIPracticeIn(BaseModel):
    count: int = Field(default=5, ge=3, le=10)
    focus: Literal["lesson", "failed_notions"] = "lesson"


class AIPracticeExercise(BaseModel):
    id: uuid.UUID
    position: int
    type: str
    skill: str
    prompt: dict[str, Any]


class AIPracticeOut(BaseModel):
    batch_id: uuid.UUID
    exercises: list[AIPracticeExercise]
    rejected_count: int


class CompleteOut(BaseModel):
    lesson_status: LessonStatus
    next_lesson_id: uuid.UUID | None


# --- helpers ----------------------------------------------------------------------------------


def _answered_at(value: datetime | None) -> datetime:
    """Client time, bounded: never in the future (DEC-039)."""
    now = utcnow()
    if value is None or value > now + CLOCK_SKEW:
        return now
    return value


def _key_explanation(key: dict[str, Any]) -> str | None:
    value = key.get("explanation")
    return str(value) if value else None


async def _grade(
    session: AsyncSession,
    principal: Principal,
    opened: OpenLesson,
    kind: str,
    prompt: dict[str, Any],
    key: dict[str, Any],
    answer: dict[str, Any],
) -> tuple[float, Feedback | None]:
    try:
        graded = grade_learner(kind, prompt, key, answer)
    except ExerciseSpecError as exc:
        raise AppError(422, "invalid_answer", "Réponse illisible pour cet exercice.") from exc
    if graded is not None:
        return graded.ratio, None
    ratio, feedback = await ai.correct_free_text(
        session,
        user_id=principal.user_id,
        school_id=opened.school_id,
        prompt=prompt,
        answer_key=key,
        text=str(answer.get("text", "")),
        language=opened.course.language_code,
        level=opened.course.cefr_level,
    )
    return ratio, Feedback(**feedback)


def _is_correct(kind: str, ratio: float) -> bool:
    # A free text is "correct" when at least 70 % of its criteria are met.
    return ratio >= (0.7 if kind == ExerciseType.FREE_TEXT else 1.0)


async def _notions_of(session: AsyncSession, exercise_ids: list[uuid.UUID]) -> list[Notion]:
    if not exercise_ids:
        return []
    rows = await session.scalars(
        select(Notion)
        .join(ExerciseNotion, ExerciseNotion.notion_id == Notion.id)
        .where(ExerciseNotion.exercise_id.in_(exercise_ids))
        .order_by(Notion.front)
        .distinct()
    )
    return list(rows.all())


def _notion_out(notion: Notion) -> FailedNotion:
    return FailedNotion(
        id=notion.id,
        kind=notion.kind.value,
        front=notion.front,
        back=notion.back,
        explanation=notion.explanation,
    )


async def _notions_by_exercise(
    session: AsyncSession, exercise_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[Notion]]:
    if not exercise_ids:
        return {}
    rows = await session.execute(
        select(ExerciseNotion.exercise_id, Notion)
        .join(Notion, Notion.id == ExerciseNotion.notion_id)
        .where(ExerciseNotion.exercise_id.in_(exercise_ids))
    )
    out: dict[uuid.UUID, list[Notion]] = {}
    for exercise_id, notion in rows.all():
        out.setdefault(exercise_id, []).append(notion)
    return out


def _encounter(opened: OpenLesson, kind: SourceType, source_id: uuid.UUID) -> memory.Encounter:
    return memory.Encounter(
        source_type=kind,
        source_id=source_id,
        path=LearningPath.SCHOOL,
        school_id=opened.school_id,
        label=opened.lesson.title,
    )


async def _to_memory(
    session: AsyncSession,
    principal: Principal,
    opened: OpenLesson,
    exercise: Exercise,
    ratio: float,
    feedback: dict[str, Any] | None,
    *,
    answered_at: datetime,
    response_time_ms: int | None,
    hint_used: bool,
) -> None:
    """An answer feeds the memory (Phase 9): the exercise's notions get a review event and
    the corrections of a free text become personal notions (REQ-SRS-006, REQ-SRS-015)."""
    notions = (await _notions_by_exercise(session, [exercise.id])).get(exercise.id, [])
    encounter = _encounter(opened, SourceType.EXERCISE, exercise.id)
    await memory.record_answer(
        session,
        user_id=principal.user_id,
        notions=notions,
        encounter=encounter,
        kind=exercise.type.value,
        ratio=ratio,
        reviewed_at=answered_at,
        response_time_ms=response_time_ms,
        hint_used=hint_used,
    )
    await memory.record_corrections(
        session,
        user_id=principal.user_id,
        language_code=opened.course.language_code,
        feedback=feedback,
        encounter=_encounter(opened, SourceType.CORRECTION, exercise.id),
        reviewed_at=answered_at,
    )


async def _lesson_to_memory(
    session: AsyncSession, principal: Principal, opened: OpenLesson
) -> None:
    """A validated lesson: all the notions it teaches join the learner's memory."""
    exercises = await published_exercises(session, opened.lesson.id)
    notions = await _notions_of(session, [e.id for e in exercises])
    await memory.meet_all(
        session,
        principal.user_id,
        notions,
        _encounter(opened, SourceType.LESSON, opened.lesson.id),
    )


async def _progress_row(
    session: AsyncSession, principal: Principal, opened: OpenLesson
) -> LessonProgress:
    row = await session.scalar(
        select(LessonProgress)
        .where(
            LessonProgress.user_id == principal.user_id,
            LessonProgress.lesson_id == opened.lesson.id,
        )
        .with_for_update()
    )
    if row is None:
        row = LessonProgress(
            id=uuid7(),
            user_id=principal.user_id,
            lesson_id=opened.lesson.id,
            school_id=opened.school_id,
            status=LessonStatus.IN_PROGRESS,
            attempts=0,
            updated_at=utcnow(),
        )
        session.add(row)
    return row


# --- practice answers -------------------------------------------------------------------------


async def answer_exercise(
    session: AsyncSession, principal: Principal, exercise_id: uuid.UUID, body: AnswerIn
) -> AnswerResult:
    exercise = await session.get(Exercise, exercise_id)
    if exercise is None or exercise.lesson_id is None:
        raise not_found()
    opened = await open_lesson(session, principal, exercise.lesson_id)
    sets = exercise_sets(await published_exercises(session, opened.lesson.id))
    if exercise.id not in {e.id for e in sets.practice}:
        # Drafts are invisible; assessment-only exercises are answered in an assessment.
        raise not_found()
    if body.client_event_id is not None:
        previous = await session.scalar(
            select(ExerciseAttempt).where(
                ExerciseAttempt.client_event_id == body.client_event_id,
                ExerciseAttempt.user_id == principal.user_id,
            )
        )
        if previous is not None:  # a retried request: same result, nothing recorded twice
            reveal = await _may_reveal(session, principal, opened, sets, exercise)
            return _result(exercise, previous.score or 0.0, previous.ai_feedback, reveal=reveal)
    ratio, feedback = await _grade(
        session,
        principal,
        opened,
        exercise.type.value,
        exercise.prompt,
        exercise.answer_key,
        body.answer,
    )
    answered_at = _answered_at(body.answered_at)
    session.add(
        ExerciseAttempt(
            id=uuid7(),
            user_id=principal.user_id,
            exercise_id=exercise.id,
            school_id=opened.school_id,
            context=AttemptContext(body.context),
            answer=body.answer,
            is_correct=_is_correct(exercise.type.value, ratio),
            score=ratio,
            response_time_ms=body.response_time_ms,
            hint_used=body.hint_used,
            ai_feedback=feedback.model_dump() if feedback else None,
            client_event_id=body.client_event_id,
            answered_at=answered_at,
            received_at=utcnow(),
        )
    )
    await _to_memory(
        session,
        principal,
        opened,
        exercise,
        ratio,
        feedback.model_dump() if feedback else None,
        answered_at=answered_at,
        response_time_ms=body.response_time_ms,
        hint_used=body.hint_used,
    )
    reveal = await _may_reveal(session, principal, opened, sets, exercise)
    await _touch(session, principal, opened)
    return _result(exercise, ratio, feedback.model_dump() if feedback else None, reveal=reveal)


async def _may_reveal(
    session: AsyncSession,
    principal: Principal,
    opened: OpenLesson,
    sets: ExerciseSets,
    exercise: Exercise,
) -> bool:
    if exercise.id not in {e.id for e in sets.assessment}:
        return True
    row = await session.scalar(
        select(LessonProgress).where(
            LessonProgress.user_id == principal.user_id,
            LessonProgress.lesson_id == opened.lesson.id,
        )
    )
    return row is not None and row.status == LessonStatus.VALIDATED


def _result(
    exercise: Exercise, ratio: float, feedback: dict[str, Any] | None, *, reveal: bool
) -> AnswerResult:
    return AnswerResult(
        exercise_id=exercise.id,
        is_correct=_is_correct(exercise.type.value, ratio),
        score=ratio,
        correct_answer=(
            correct_answer(exercise.type.value, exercise.prompt, exercise.answer_key)
            if reveal
            else None
        ),
        explanation=_key_explanation(exercise.answer_key) if reveal else None,
        feedback=Feedback(**feedback) if feedback else None,
    )


async def _touch(session: AsyncSession, principal: Principal, opened: OpenLesson) -> None:
    """First activity on a lesson marks it in progress."""
    row = await _progress_row(session, principal, opened)
    row.updated_at = utcnow()


# --- assessment -------------------------------------------------------------------------------


async def start_assessment(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> tuple[AssessmentOut, bool]:
    """Returns (assessment, created). An unfinished attempt is resumed, not duplicated."""
    opened = await open_lesson(session, principal, lesson_id)
    sets = exercise_sets(await published_exercises(session, opened.lesson.id))
    if not sets.assessment:
        raise AppError(
            409,
            "no_assessment",
            "Cette leçon n'a pas d'évaluation : elle est validée par sa lecture.",
        )
    by_id = {str(e.id): e for e in sets.assessment}
    attempt = await session.scalar(
        select(AssessmentAttempt).where(
            AssessmentAttempt.user_id == principal.user_id,
            AssessmentAttempt.lesson_id == opened.lesson.id,
            AssessmentAttempt.status == AttemptStatus.IN_PROGRESS,
        )
    )
    created = attempt is None or any(i not in by_id for i in attempt.exercise_ids)
    if created:
        if attempt is not None:
            await session.delete(attempt)  # the lesson changed since: start afresh
        threshold = (await load_pedagogy_settings(session)).lesson_pass_threshold
        attempt = AssessmentAttempt(
            id=uuid7(),
            user_id=principal.user_id,
            lesson_id=opened.lesson.id,
            school_id=opened.school_id,
            status=AttemptStatus.IN_PROGRESS,
            exercise_ids=list(by_id),
            pass_threshold=threshold,
            started_at=utcnow(),
        )
        session.add(attempt)
        await _touch(session, principal, opened)
        await session.flush()
    assert attempt is not None
    order = list(attempt.exercise_ids)
    _rng.shuffle(order)  # question order varies between attempts
    return (
        AssessmentOut(
            attempt_id=attempt.id,
            lesson_id=opened.lesson.id,
            pass_threshold=attempt.pass_threshold,
            started_at=attempt.started_at,
            exercises=[learner_exercise(by_id[i], n, _rng) for n, i in enumerate(order)],
        ),
        created,
    )


async def submit_assessment(
    session: AsyncSession, principal: Principal, attempt_id: uuid.UUID, body: SubmitIn
) -> SubmitResult:
    attempt = await session.scalar(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.id == attempt_id, AssessmentAttempt.user_id == principal.user_id)
        .with_for_update()
    )
    if attempt is None:
        raise not_found()
    opened = await open_lesson(session, principal, attempt.lesson_id)
    if attempt.status != AttemptStatus.IN_PROGRESS:
        if body.client_event_id is not None and body.client_event_id == attempt.client_event_id:
            return await _submitted(session, principal, opened, attempt)
        raise AppError(409, "already_submitted", "Cette évaluation a déjà été rendue.")
    exercises = {e.id: e for e in await published_exercises(session, opened.lesson.id)}
    wanted = [uuid.UUID(i) for i in attempt.exercise_ids]
    if any(i not in exercises for i in wanted):
        await session.delete(attempt)
        raise AppError(
            409, "assessment_changed", "La leçon a été modifiée : recommencez l'évaluation."
        )
    answers = {a.exercise_id: a for a in body.answers}
    if any(i not in set(wanted) for i in answers):
        raise AppError(422, "unknown_exercise", "Réponse à un exercice hors de l'évaluation.")

    # Grade everything first (the AI may fail): nothing is written before all succeeded.
    graded: list[tuple[Exercise, SubmittedAnswer | None, float, Feedback | None]] = []
    for exercise_id in wanted:
        exercise = exercises[exercise_id]
        given = answers.get(exercise_id)
        if given is None or given.answer is None:
            graded.append((exercise, given, 0.0, None))
            continue
        try:
            ratio, feedback = await _grade(
                session,
                principal,
                opened,
                exercise.type.value,
                exercise.prompt,
                exercise.answer_key,
                given.answer,
            )
        except AppError as exc:
            if exc.code != "invalid_answer":
                raise
            ratio, feedback = 0.0, None  # an unreadable answer counts as wrong
        graded.append((exercise, given, ratio, feedback))

    now = utcnow()
    for exercise, given, ratio, feedback in graded:
        session.add(
            ExerciseAttempt(
                id=uuid7(),
                user_id=principal.user_id,
                exercise_id=exercise.id,
                assessment_attempt_id=attempt.id,
                school_id=attempt.school_id,
                context=AttemptContext.ASSESSMENT,
                answer=given.answer if given and given.answer is not None else {},
                is_correct=_is_correct(exercise.type.value, ratio),
                score=ratio,
                response_time_ms=given.response_time_ms if given else None,
                ai_feedback=feedback.model_dump() if feedback else None,
                answered_at=now,
                received_at=now,
            )
        )
    for exercise, given, ratio, feedback in graded:
        await _to_memory(
            session,
            principal,
            opened,
            exercise,
            ratio,
            feedback.model_dump() if feedback else None,
            answered_at=now,
            response_time_ms=given.response_time_ms if given else None,
            hint_used=False,
        )
    score = score_percent([(ratio, exercise.points) for exercise, _, ratio, _ in graded])
    attempt.score = score
    attempt.passed = score >= attempt.pass_threshold
    attempt.status = AttemptStatus.SCORED
    attempt.submitted_at = attempt.scored_at = now
    attempt.client_event_id = body.client_event_id

    row = await _progress_row(session, principal, opened)
    was_validated = row.status == LessonStatus.VALIDATED
    row.attempts += 1
    row.last_score = score
    row.best_score = max(row.best_score or 0.0, score)
    row.updated_at = now
    if attempt.passed or was_validated:  # a validated lesson stays validated
        row.status = LessonStatus.VALIDATED
        row.validated_at = row.validated_at or now
    else:
        row.status = LessonStatus.NEEDS_REINFORCEMENT
    if attempt.passed and not was_validated:
        await _lesson_to_memory(session, principal, opened)
    await session.flush()
    # §21: a scored lesson may complete the Parcours 1 window (proposal only, DEC-021).
    await progress.evaluate(
        session, principal.user_id, opened.course.language_code, LearningPath.SCHOOL
    )
    return await _submitted(
        session,
        principal,
        opened,
        attempt,
        graded=[(e.id, r, f) for e, _, r, f in graded],
        unlocked_now=bool(attempt.passed and not was_validated),
    )


async def _submitted(
    session: AsyncSession,
    principal: Principal,
    opened: OpenLesson,
    attempt: AssessmentAttempt,
    *,
    graded: list[tuple[uuid.UUID, float, Feedback | None]] | None = None,
    unlocked_now: bool = False,
) -> SubmitResult:
    if graded is None:  # replay of an already scored submission
        rows = await session.scalars(
            select(ExerciseAttempt).where(ExerciseAttempt.assessment_attempt_id == attempt.id)
        )
        graded = [
            (r.exercise_id, r.score or 0.0, Feedback(**r.ai_feedback) if r.ai_feedback else None)
            for r in rows.all()
        ]
    exercises = {e.id: e for e in await published_exercises(session, opened.lesson.id)}
    failed = [i for i, ratio, _ in graded if ratio < 1.0]
    notions = await _notions_of(session, failed)
    sets = exercise_sets(list(exercises.values()))
    row = await _progress_row(session, principal, opened)
    return SubmitResult(
        attempt_id=attempt.id,
        score=attempt.score or 0.0,
        passed=bool(attempt.passed),
        pass_threshold=attempt.pass_threshold,
        lesson_status=row.status,
        best_score=row.best_score,
        next_lesson_id=opened.next_lesson_id if unlocked_now else None,
        results=[
            ItemResult(
                exercise_id=i,
                is_correct=_is_correct(exercises[i].type.value if i in exercises else "mcq", ratio),
                score=ratio,
                feedback=feedback,
            )
            for i, ratio, feedback in graded
        ],
        failed_notions=[_notion_out(n) for n in notions],
        reinforcement_available=not attempt.passed
        and any(e.type != ExerciseType.FLASHCARD for e in sets.practice),
    )


async def complete_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> CompleteOut:
    """A lesson without any gradable exercise is validated by reading it (DEC-069)."""
    opened = await open_lesson(session, principal, lesson_id)
    sets = exercise_sets(await published_exercises(session, opened.lesson.id))
    if sets.assessment:
        raise AppError(
            409, "assessment_required", "Cette leçon se valide en réussissant son évaluation."
        )
    row = await _progress_row(session, principal, opened)
    first = row.status != LessonStatus.VALIDATED
    row.status = LessonStatus.VALIDATED
    row.validated_at = row.validated_at or utcnow()
    row.updated_at = utcnow()
    if first:
        await _lesson_to_memory(session, principal, opened)
    return CompleteOut(
        lesson_status=row.status, next_lesson_id=opened.next_lesson_id if first else None
    )


# --- reinforcement ----------------------------------------------------------------------------


async def _last_failed(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> tuple[AssessmentAttempt | None, list[uuid.UUID]]:
    attempt = await session.scalar(
        select(AssessmentAttempt)
        .where(
            AssessmentAttempt.user_id == principal.user_id,
            AssessmentAttempt.lesson_id == lesson_id,
            AssessmentAttempt.status == AttemptStatus.SCORED,
        )
        .order_by(AssessmentAttempt.scored_at.desc())
        .limit(1)
    )
    if attempt is None:
        return None, []
    failed = await session.scalars(
        select(ExerciseAttempt.exercise_id).where(
            ExerciseAttempt.assessment_attempt_id == attempt.id, ExerciseAttempt.score < 1.0
        )
    )
    return attempt, list(failed.all())


async def reinforcement(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> ReinforcementOut:
    """The notions failed in the last assessment and the lesson's practice exercises that
    train them (all practice exercises when none is linked to those notions)."""
    opened = await open_lesson(session, principal, lesson_id)
    attempt, failed = await _last_failed(session, principal, opened.lesson.id)
    notions = await _notions_of(session, failed)
    sets = exercise_sets(await published_exercises(session, opened.lesson.id))
    gradable = [e for e in sets.practice if e.type != ExerciseType.FLASHCARD]
    chosen = gradable
    if notions:
        links = await session.scalars(
            select(ExerciseNotion.exercise_id).where(
                ExerciseNotion.notion_id.in_([n.id for n in notions]),
                ExerciseNotion.exercise_id.in_([e.id for e in gradable] or [uuid7()]),
            )
        )
        linked = set(links.all())
        chosen = [e for e in gradable if e.id in linked] or gradable
    return ReinforcementOut(
        last_score=attempt.score if attempt else None,
        failed_notions=[_notion_out(n) for n in notions],
        exercises=[learner_exercise(e, i, _rng) for i, e in enumerate(chosen)],
    )


# --- AI practice ------------------------------------------------------------------------------


async def _lesson_source(session: AsyncSession, opened: OpenLesson) -> str:
    """The lesson's text and the text of the PDFs it shows."""
    parts = [await lesson_text(session, opened.lesson)]
    doc_ids = (
        await session.scalars(
            select(LessonBlock.body["document_id"].astext).where(
                LessonBlock.lesson_id == opened.lesson.id,
                LessonBlock.kind == BlockKind.DOCUMENT,
            )
        )
    ).all()
    for raw in doc_ids:
        document = await session.get(Document, uuid.UUID(raw))
        if document is not None and document.extracted_text:
            parts.append(documents.text_of(document))
    return "\n\n".join(p for p in parts if p)


async def create_ai_practice(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, body: AIPracticeIn
) -> AIPracticeOut:
    opened = await open_lesson(session, principal, lesson_id)
    raw = await load_raw_settings(session)
    if raw.get("ai_enabled", True) is False:
        raise AppError(503, "ai_disabled", "L'IA est désactivée par la plateforme.")
    source = await _lesson_source(session, opened)
    if len(source) < 80:
        raise AppError(409, "source_too_short", "Cette leçon contient trop peu de texte pour l'IA.")
    await hit(
        "ai_practice_user",
        str(principal.user_id),
        limit=int(raw.get("ai_practice_per_user_per_day", AI_PRACTICE_PER_DAY)),
        window_seconds=86400,
    )
    focus: list[str] = []
    if body.focus == "failed_notions":
        _, failed = await _last_failed(session, principal, opened.lesson.id)
        focus = [f"{n.front} — {n.back}" for n in await _notions_of(session, failed)]
    # Examples only from exercises outside the assessment: a generated item copying an
    # assessment prompt would come with its key.
    sets = exercise_sets(await published_exercises(session, opened.lesson.id))
    graded = {e.id for e in sets.assessment}
    examples = [
        {"type": e.type.value, "prompt": e.prompt}
        for e in sets.practice
        if e.type != ExerciseType.FLASHCARD and e.id not in graded
    ][:4]
    task = {
        "kind": "exercises",
        "count": body.count,
        "types": ai.PRACTICE_TYPES,
        "language": opened.course.language_code,
        "cefr_level": opened.course.cefr_level,
        "lesson_title": opened.lesson.title,
        "lesson_objective": opened.lesson.objective,
        "focus": focus,
        "examples": examples,
    }
    output, sent = await ai.generate_practice(
        session, user_id=principal.user_id, school_id=opened.school_id, source=source, task=task
    )
    batch_id = uuid7()
    items: list[AIPracticeItem] = []
    rejected = 0
    seen: set[str] = set()
    for generated in output.exercises:
        if len(items) >= body.count:
            break
        if generated.type not in ai.PRACTICE_TYPES or not ai.anchored(
            generated.source_excerpt, sent
        ):
            rejected += 1
            continue
        try:
            prompt, key = validate_exercise(generated.type, generated.prompt, generated.answer_key)
        except ExerciseSpecError:
            rejected += 1
            continue
        fingerprint = f"{generated.type}:{sorted(prompt.items())}"
        if fingerprint in seen:
            rejected += 1
            continue
        seen.add(fingerprint)
        item = AIPracticeItem(
            id=uuid7(),
            user_id=principal.user_id,
            lesson_id=opened.lesson.id,
            batch_id=batch_id,
            position=len(items),
            type=generated.type,
            skill=generated.skill,
            difficulty=generated.difficulty,
            prompt=prompt,
            answer_key=key,
            notion_keys=list(generated.notion_keys),
            created_at=utcnow(),
        )
        session.add(item)
        items.append(item)
    await session.flush()
    return AIPracticeOut(
        batch_id=batch_id,
        exercises=[
            AIPracticeExercise(
                id=item.id,
                position=item.position,
                type=item.type,
                skill=item.skill,
                prompt=present(item.type, item.prompt, _rng),
            )
            for item in items
        ],
        rejected_count=rejected,
    )


async def _practice_to_memory(
    session: AsyncSession,
    principal: Principal,
    opened: OpenLesson,
    item: AIPracticeItem,
    ratio: float,
) -> None:
    """AI practice trains the lesson's notions it names (keys matched against the lesson's
    own notions; unknown keys are ignored, the AI never creates a notion here)."""
    keys = {normalized_key(str(k)) for k in item.notion_keys}
    if not keys:
        return
    exercises = await published_exercises(session, opened.lesson.id)
    notions = [
        n
        for n in await _notions_of(session, [e.id for e in exercises])
        if n.normalized_key in keys or normalized_key(n.front) in keys
    ]
    await memory.record_answer(
        session,
        user_id=principal.user_id,
        notions=notions,
        encounter=_encounter(opened, SourceType.AI_PRACTICE, item.id),
        kind=item.type,
        ratio=ratio,
        reviewed_at=item.answered_at or utcnow(),
        training=True,
    )


class AIPracticeAnswerIn(BaseModel):
    answer: dict[str, Any]


async def answer_ai_practice(
    session: AsyncSession, principal: Principal, item_id: uuid.UUID, body: AIPracticeAnswerIn
) -> AnswerResult:
    item = await session.scalar(
        select(AIPracticeItem).where(
            AIPracticeItem.id == item_id, AIPracticeItem.user_id == principal.user_id
        )
    )
    if item is None:
        raise not_found()
    opened = await open_lesson(session, principal, item.lesson_id)  # still allowed to study it
    ratio, _ = await _grade(
        session, principal, opened, item.type, item.prompt, item.answer_key, body.answer
    )
    item.answer, item.score, item.answered_at = body.answer, ratio, utcnow()
    item.is_correct = _is_correct(item.type, ratio)
    await _practice_to_memory(session, principal, opened, item, ratio)
    return AnswerResult(
        exercise_id=item.id,
        is_correct=item.is_correct,
        score=ratio,
        correct_answer=correct_answer(item.type, item.prompt, item.answer_key),
        explanation=_key_explanation(item.answer_key),
    )
