"""Teacher and school follow-up (Phase 12, §30, §40, DEC-007, RBAC_MATRIX §5).

Every figure here is **Parcours 1 only** and comes from the SECURITY DEFINER `follow_*`
functions (migrations 37e2cacf6b7e, 5b8d1f0c2e44): the class's active students, the lessons
of the courses assigned to it, the notions of those lessons, events in the school's context.
Staff never read the learners' personal tables directly and never see conversations or their
reviews.
The SRS state shown to staff is **replayed from the non-conversation events only**: the stored
projection mixes both paths (a class notion failed in a conversation would otherwise show as
fragile). `scope.class_in_scope` checks role → tenant → assignment first (out of scope: 404); the
functions check it again in the database.
"""

import contextlib
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, NamedTuple

from pydantic import BaseModel
from redis.exceptions import RedisError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import not_found
from app.core.redis import get_redis
from app.domain.follow import (
    StudentSignals,
    mean,
    regularity_pct,
    student_alert,
    week_start,
    week_starts,
)
from app.domain.srs import (
    ExerciseType,
    NotionSignal,
    ReviewInput,
    ReviewSource,
    SelfRating,
    new_card_state,
    recompute_status,
    replay,
)
from app.modules.content.models import Notion
from app.modules.identity.models import User
from app.modules.memory import engine
from app.modules.organization.models import ClassEnrollment, EnrollmentStatus, SchoolClass
from app.modules.platform.settings_store import load_pedagogy_settings
from app.modules.school import scope

WEEKS = 8
ERROR_RATIO = 0.5  # an answer under half the points counts as failed (as in memory.engine)

# --- schemas ----------------------------------------------------------------------------------


class StudentRow(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    level: str | None
    lessons_validated: int
    lessons_attempted: int
    avg_score: float | None
    last_activity_at: datetime | None
    due_reviews: int
    reviews_done_30d: int
    review_regularity_pct: float | None
    alert: str | None


class LessonRow(BaseModel):
    lesson_id: uuid.UUID
    title: str
    course_title: str
    students_attempted: int
    validated_pct: float
    avg_score: float | None


class NotionRow(BaseModel):
    notion_id: uuid.UUID
    front: str
    kind: str
    occurrences: int = 0
    students: int = 0
    failure_rate: float | None = None
    lapses: int = 0
    majority: bool = False


class WeekRow(BaseModel):
    week: str
    active_students: int
    exercises: int
    reviews: int
    avg_score: float | None


class AIFullMark(BaseModel):
    """A free answer the AI gave full marks: to re-read (KI-022, DEC-079)."""

    attempt_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    lesson_id: uuid.UUID
    lesson_title: str
    question: str
    answer: str
    in_assessment: bool
    answered_at: datetime


class ClassFollowOut(BaseModel):
    class_id: uuid.UUID
    name: str
    language_code: str
    cefr_level: str
    students: list[StudentRow]
    lessons: list[LessonRow]
    frequent_errors: list[NotionRow]
    difficult_notions: list[NotionRow]
    notions_to_review: list[NotionRow]
    activity: list[WeekRow]
    avg_score_30d: float | None
    active_students_7d: int
    ai_full_marks: list[AIFullMark] = []


class StudentLesson(BaseModel):
    lesson_id: uuid.UUID
    title: str
    course_title: str
    status: str | None
    best_score: float | None
    last_score: float | None
    attempts: int
    validated_at: datetime | None


class TimelinePoint(BaseModel):
    at: datetime
    lesson_title: str
    score: float
    passed: bool


class LevelEvent(BaseModel):
    kind: str  # proposal | change
    direction: str
    from_level: str
    to_level: str
    status: str | None
    occurred_at: datetime


class StudentNotion(BaseModel):
    front: str
    kind: str
    status: str
    due_at: datetime | None
    lapses: int


class HistoryItem(BaseModel):
    type: str  # lesson_validated | assessment | reviews | level
    at: datetime
    title: str
    score: float | None = None


class StudentFollowOut(BaseModel):
    student: StudentRow
    class_id: uuid.UUID
    class_name: str
    lessons: list[StudentLesson]
    timeline: list[TimelinePoint]
    frequent_errors: list[NotionRow]
    notions_to_review: list[StudentNotion]
    level_history: list[LevelEvent]
    history: list[HistoryItem]


class DashboardClass(BaseModel):
    id: uuid.UUID
    name: str
    language_code: str
    cefr_level: str
    students: int
    avg_score_30d: float | None
    active_students_7d: int
    lessons_needing_attention: int


class DashboardAlert(BaseModel):
    class_id: uuid.UUID
    class_name: str
    student_id: uuid.UUID
    first_name: str
    last_name: str
    type: str


class FollowDashboardOut(BaseModel):
    classes: list[DashboardClass]
    alerts: list[DashboardAlert]
    difficult_notions: list[NotionRow]


# --- raw data ---------------------------------------------------------------------------------


async def _rows(session: AsyncSession, fn: str, **params: Any) -> list[Any]:
    args = ", ".join(f":{k}" for k in params)
    result = await session.execute(text(f"SELECT * FROM {fn}({args})"), params)  # noqa: S608
    return list(result.mappings().all())


def _review_input(r: Any) -> ReviewInput:
    return ReviewInput(
        event_id=str(r["event_id"]),
        reviewed_at=r["reviewed_at"],
        source=ReviewSource(r["source"]),
        exercise_type=ExerciseType(r["exercise_type"]) if r["exercise_type"] else None,
        correct=r["correct"],
        partial_score=r["partial_score"],
        response_time_ms=r["response_time_ms"],
        hint_used=bool(r["hint_used"]),
        self_rating=SelfRating(r["self_rating"]) if r["self_rating"] else None,
        signal=NotionSignal(r["signal"]) if r["signal"] else None,
    )


async def _p1_states(session: AsyncSession, rows: list[Any], now: datetime) -> list[Any]:
    """SRS state of each (student, class notion) replayed from Parcours 1 events only (DEC-007,
    DEC-075), with the same pure engine and settings as the learner's own projection."""
    config = await engine.srs_config(session)
    grouped: dict[uuid.UUID, list[Any]] = defaultdict(list)
    for r in rows:
        grouped[r["learner_notion_id"]].append(r)
    states = []
    for learner_notion_id, items in grouped.items():
        head = items[0]
        events = sorted(
            (_review_input(r) for r in items if r["event_id"] is not None),
            key=lambda e: (e.reviewed_at, e.event_id),
        )
        seen = min([head["first_seen_at"], *(e.reviewed_at for e in events[:1])])
        start = new_card_state(seen, max(1, min(5, head["base_difficulty"] or 3)), config)
        state = recompute_status(
            replay(start, events, config, fuzz_seed=str(learner_notion_id)), now, config
        )
        states.append(
            {
                "user_id": head["user_id"],
                "notion_id": head["notion_id"],
                "status": "suspended" if head["suspended"] else state.status.value,
                "due_at": state.due_at,
                "lapses": state.lapses,
                "last_reviewed_at": state.last_reviewed_at,
            }
        )
    return states


class _LessonRef(NamedTuple):
    title: str


class _ClassData:
    """Everything one class's follow-up needs, read once through the follow functions."""

    def __init__(self) -> None:
        self.students: dict[uuid.UUID, tuple[User, datetime]] = {}
        self.levels: dict[uuid.UUID, str | None] = {}
        self.lessons: dict[uuid.UUID, tuple[_LessonRef, str]] = {}
        self.progress: list[Any] = []
        self.assessments: list[Any] = []
        self.attempts: list[Any] = []
        self.states: list[Any] = []
        self.reviews: list[Any] = []
        self.exercise_notions: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
        self.notions: dict[uuid.UUID, Notion] = {}


async def _load(session: AsyncSession, cls: SchoolClass, now: datetime) -> _ClassData:
    d = _ClassData()
    c = cls.id
    student_ids = [r["user_id"] for r in await _rows(session, "follow_class_students", c=c)]
    if student_ids:
        users = await session.execute(
            select(User, ClassEnrollment.enrolled_at)
            .join(ClassEnrollment, ClassEnrollment.user_id == User.id)
            .where(
                ClassEnrollment.class_id == c,
                ClassEnrollment.status == EnrollmentStatus.ACTIVE,
                User.id.in_(student_ids),
            )
            .order_by(User.last_name, User.first_name)
        )
        d.students = {u.id: (u, at) for u, at in users.all()}
    d.levels = {r["user_id"]: r["level"] for r in await _rows(session, "follow_levels", c=c)}
    # Titles through the follow guards, not the school's content rights (KI-028).
    d.lessons = {
        r["lesson_id"]: (_LessonRef(r["title"]), r["course_title"])
        for r in await _rows(session, "follow_lesson_titles", c=c)
    }
    d.progress = await _rows(session, "follow_lesson_progress", c=c)
    d.assessments = await _rows(session, "follow_assessments", c=c)
    d.attempts = await _rows(
        session, "follow_exercise_attempts", c=c, since=now - timedelta(days=90)
    )
    d.states = await _p1_states(session, await _rows(session, "follow_notion_events", c=c), now)
    d.reviews = await _rows(session, "follow_reviews", c=c, since=now - timedelta(weeks=WEEKS))
    exercise_ids = {r["exercise_id"] for r in d.attempts}
    notion_ids = {r["notion_id"] for r in d.states}
    if exercise_ids:
        from app.modules.content.models import ExerciseNotion

        links = await session.execute(
            select(ExerciseNotion.exercise_id, ExerciseNotion.notion_id).where(
                ExerciseNotion.exercise_id.in_(exercise_ids)
            )
        )
        for exercise_id, notion_id in links.all():
            d.exercise_notions[exercise_id].append(notion_id)
            notion_ids.add(notion_id)
    if notion_ids:
        notions = await session.scalars(select(Notion).where(Notion.id.in_(notion_ids)))
        d.notions = {n.id: n for n in notions.all()}
    return d


# --- indicators -------------------------------------------------------------------------------


def _student_rows(
    d: _ClassData, now: datetime, low_threshold: float, inactive_days: int
) -> list[StudentRow]:
    progress: dict[uuid.UUID, list[Any]] = defaultdict(list)
    for r in d.progress:
        progress[r["user_id"]].append(r)
    last: dict[uuid.UUID, datetime] = {}

    def touch(user_id: uuid.UUID, at: datetime | None) -> None:
        if at is not None and (user_id not in last or at > last[user_id]):
            last[user_id] = at

    for r in d.progress:
        touch(r["user_id"], r["updated_at"])
    for r in d.attempts:
        touch(r["user_id"], r["answered_at"])
    for r in d.reviews:
        touch(r["user_id"], r["reviewed_at"])
    month = now - timedelta(days=30)
    done: dict[uuid.UUID, int] = defaultdict(int)
    for r in d.reviews:
        if r["reviewed_at"] >= month:
            done[r["user_id"]] += 1
    due: dict[uuid.UUID, int] = defaultdict(int)
    overdue: dict[uuid.UUID, int] = defaultdict(int)
    for r in d.states:
        if r["status"] == "suspended":
            continue
        if r["status"] == "fragile" or (r["due_at"] is not None and r["due_at"] <= now):
            due[r["user_id"]] += 1
        if r["due_at"] is not None and r["due_at"] <= now - timedelta(days=1):
            overdue[r["user_id"]] += 1
    out = []
    for user_id, (user, enrolled_at) in d.students.items():
        rows = progress[user_id]
        scores = [r["best_score"] for r in rows if r["best_score"] is not None]
        avg = mean(scores)
        signals = StudentSignals(avg, len(scores), last.get(user_id), enrolled_at)
        out.append(
            StudentRow(
                id=user_id,
                first_name=user.first_name,
                last_name=user.last_name,
                level=d.levels.get(user_id),
                lessons_validated=sum(1 for r in rows if r["status"] == "validated"),
                lessons_attempted=len(scores),
                avg_score=avg,
                last_activity_at=last.get(user_id),
                due_reviews=due[user_id],
                reviews_done_30d=done[user_id],
                review_regularity_pct=regularity_pct(done[user_id], overdue[user_id]),
                alert=student_alert(
                    signals, now=now, low_threshold=low_threshold, inactive_days=inactive_days
                ),
            )
        )
    return out


def _lesson_rows(d: _ClassData) -> list[LessonRow]:
    by_lesson: dict[uuid.UUID, list[Any]] = defaultdict(list)
    for r in d.progress:
        by_lesson[r["lesson_id"]].append(r)
    total = len(d.students) or 1
    out = []
    for lesson_id, (lesson, course_title) in d.lessons.items():
        rows = [r for r in by_lesson[lesson_id] if r["user_id"] in d.students]
        validated = sum(1 for r in rows if r["status"] == "validated")
        out.append(
            LessonRow(
                lesson_id=lesson_id,
                title=lesson.title,
                course_title=course_title,
                students_attempted=sum(1 for r in rows if r["attempts"]),
                validated_pct=round(100 * validated / total, 1),
                avg_score=mean(r["best_score"] for r in rows if r["best_score"] is not None),
            )
        )
    return out


def _notion(d: _ClassData, notion_id: uuid.UUID, **values: Any) -> NotionRow | None:
    notion = d.notions.get(notion_id)
    if notion is None:
        return None
    return NotionRow(notion_id=notion_id, front=notion.front, kind=notion.kind.value, **values)


def _errors(d: _ClassData, since: datetime, users: set[uuid.UUID]) -> list[NotionRow]:
    """REQ-TCH-007: the notions most often failed in the class's exercises (30 days)."""
    count: dict[uuid.UUID, int] = defaultdict(int)
    who: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for r in d.attempts:
        if r["answered_at"] < since or r["user_id"] not in users or r["score"] >= ERROR_RATIO:
            continue
        for notion_id in d.exercise_notions[r["exercise_id"]]:
            count[notion_id] += 1
            who[notion_id].add(r["user_id"])
    ranked = sorted(count, key=lambda n: (-count[n], -len(who[n])))[:8]
    rows = [_notion(d, n, occurrences=count[n], students=len(who[n])) for n in ranked]
    return [r for r in rows if r is not None]


def _difficult(d: _ClassData) -> list[NotionRow]:
    """REQ-TCH-008: highest failure rate (at least 3 answers, 90 days) or most lapses."""
    total: dict[uuid.UUID, int] = defaultdict(int)
    failed: dict[uuid.UUID, int] = defaultdict(int)
    who: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for r in d.attempts:
        for notion_id in d.exercise_notions[r["exercise_id"]]:
            total[notion_id] += 1
            if r["score"] < ERROR_RATIO:
                failed[notion_id] += 1
                who[notion_id].add(r["user_id"])
    lapses: dict[uuid.UUID, int] = defaultdict(int)
    for r in d.states:
        lapses[r["notion_id"]] += r["lapses"] or 0
    candidates = {n for n in total if total[n] >= 3} | {n for n in lapses if lapses[n]}
    rate = {n: (failed[n] / total[n] if total[n] else 0.0) for n in candidates}
    ranked = sorted(candidates, key=lambda n: (-rate[n], -lapses[n]))
    rows = [
        _notion(
            d,
            n,
            failure_rate=round(100 * rate[n], 1) if total[n] else None,
            lapses=lapses[n],
            students=len(who[n]),
            occurrences=failed[n],
        )
        for n in ranked
        if rate[n] > 0 or lapses[n]
    ][:8]
    return [r for r in rows if r is not None]


def _to_review(d: _ClassData, now: datetime) -> list[NotionRow]:
    """REQ-TCH-009: class notions due or fragile, majority flagged."""
    who: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for r in d.states:
        if r["user_id"] not in d.students or r["status"] == "suspended":
            continue
        if r["status"] == "fragile" or (r["due_at"] is not None and r["due_at"] <= now):
            who[r["notion_id"]].add(r["user_id"])
    half = len(d.students) / 2
    ranked = sorted(who, key=lambda n: -len(who[n]))[:10]
    rows = [
        _notion(d, n, students=len(who[n]), majority=len(who[n]) > half and half > 0)
        for n in ranked
    ]
    return [r for r in rows if r is not None]


def _activity(d: _ClassData, now: datetime) -> list[WeekRow]:
    weeks = week_starts(now, WEEKS)
    active: dict[Any, set[uuid.UUID]] = defaultdict(set)
    exercises: dict[Any, int] = defaultdict(int)
    reviews: dict[Any, int] = defaultdict(int)
    scores: dict[Any, list[float]] = defaultdict(list)
    for r in d.attempts:
        w = week_start(r["answered_at"])
        exercises[w] += 1
        active[w].add(r["user_id"])
    for r in d.reviews:
        w = week_start(r["reviewed_at"])
        reviews[w] += 1
        active[w].add(r["user_id"])
    for r in d.assessments:
        w = week_start(r["submitted_at"])
        scores[w].append(r["score"])
        active[w].add(r["user_id"])
    return [
        WeekRow(
            week=w.isoformat(),
            active_students=len(active[w] & set(d.students)),
            exercises=exercises[w],
            reviews=reviews[w],
            avg_score=mean(scores[w]),
        )
        for w in weeks
    ]


def _active_since(d: _ClassData, since: datetime) -> int:
    users = {r["user_id"] for r in d.attempts if r["answered_at"] >= since}
    users |= {r["user_id"] for r in d.reviews if r["reviewed_at"] >= since}
    users |= {r["user_id"] for r in d.assessments if r["submitted_at"] >= since}
    return len(users & set(d.students))


async def _class_follow(
    session: AsyncSession, cls: SchoolClass, now: datetime
) -> tuple[ClassFollowOut, _ClassData]:
    settings = await load_pedagogy_settings(session)
    d = await _load(session, cls, now)
    month = now - timedelta(days=30)
    out = ClassFollowOut(
        class_id=cls.id,
        name=cls.name,
        language_code=cls.language_code,
        cefr_level=cls.cefr_level,
        students=_student_rows(
            d, now, settings.lesson_pass_threshold, settings.follow_inactive_days
        ),
        lessons=_lesson_rows(d),
        frequent_errors=_errors(d, month, set(d.students)),
        difficult_notions=_difficult(d),
        notions_to_review=_to_review(d, now),
        activity=_activity(d, now),
        avg_score_30d=mean(r["score"] for r in d.assessments if r["submitted_at"] >= month),
        active_students_7d=_active_since(d, now - timedelta(days=7)),
    )
    return out, d


# --- routes -----------------------------------------------------------------------------------


async def class_follow(
    session: AsyncSession, principal: Principal, class_id: uuid.UUID
) -> ClassFollowOut:
    cls = await scope.class_in_scope(session, principal, class_id)
    now = utcnow()
    out, d = await _class_follow(session, cls, now)
    out.ai_full_marks = await _ai_full_marks(session, cls, d, now)
    return out


async def _ai_full_marks(
    session: AsyncSession, cls: SchoolClass, d: _ClassData, now: datetime
) -> list[AIFullMark]:
    rows = await _rows(session, "follow_ai_full_marks", c=cls.id, since=now - timedelta(days=90))
    marks = []
    for r in rows:
        student = d.students.get(r["user_id"])
        lesson = d.lessons.get(r["lesson_id"])
        if student is None or lesson is None:
            continue
        marks.append(
            AIFullMark(
                attempt_id=r["attempt_id"],
                student_id=r["user_id"],
                student_name=f"{student[0].first_name} {student[0].last_name}",
                lesson_id=r["lesson_id"],
                lesson_title=lesson[0].title,
                question=r["question"],
                answer=r["answer"],
                in_assessment=r["in_assessment"],
                answered_at=r["answered_at"],
            )
        )
    return marks


async def student_follow(
    session: AsyncSession, principal: Principal, class_id: uuid.UUID, student_id: uuid.UUID
) -> StudentFollowOut:
    cls = await scope.class_in_scope(session, principal, class_id)
    now = utcnow()
    summary, d = await _class_follow(session, cls, now)
    row = next((s for s in summary.students if s.id == student_id), None)
    if row is None:  # not an active student of this class
        raise not_found()
    progress = {r["lesson_id"]: r for r in d.progress if r["user_id"] == student_id}
    lessons = [
        StudentLesson(
            lesson_id=lesson_id,
            title=lesson.title,
            course_title=course_title,
            status=progress[lesson_id]["status"] if lesson_id in progress else None,
            best_score=progress[lesson_id]["best_score"] if lesson_id in progress else None,
            last_score=progress[lesson_id]["last_score"] if lesson_id in progress else None,
            attempts=progress[lesson_id]["attempts"] if lesson_id in progress else 0,
            validated_at=progress[lesson_id]["validated_at"] if lesson_id in progress else None,
        )
        for lesson_id, (lesson, course_title) in d.lessons.items()
    ]
    titles = {lesson_id: lesson.title for lesson_id, (lesson, _) in d.lessons.items()}
    mine = sorted(
        (r for r in d.assessments if r["user_id"] == student_id), key=lambda r: r["submitted_at"]
    )
    timeline = [
        TimelinePoint(
            at=r["submitted_at"],
            lesson_title=titles.get(r["lesson_id"], ""),
            score=r["score"],
            passed=bool(r["passed"]),
        )
        for r in mine
    ]
    to_review = []
    for r in d.states:
        if r["user_id"] != student_id or r["status"] == "suspended":
            continue
        if r["status"] == "fragile" or (r["due_at"] is not None and r["due_at"] <= now):
            notion = d.notions.get(r["notion_id"])
            if notion is not None:
                to_review.append(
                    StudentNotion(
                        front=notion.front,
                        kind=notion.kind.value,
                        status=r["status"],
                        due_at=r["due_at"],
                        lapses=r["lapses"] or 0,
                    )
                )
    levels = [
        LevelEvent(
            kind=r["kind"],
            direction=r["direction"],
            from_level=r["from_level"],
            to_level=r["to_level"],
            status=r["status"],
            occurred_at=r["occurred_at"],
        )
        for r in await _rows(session, "follow_level_history", c=cls.id)
        if r["user_id"] == student_id
    ]
    levels.sort(key=lambda e: e.occurred_at, reverse=True)
    history: list[HistoryItem] = [
        HistoryItem(type="assessment", at=p.at, title=p.lesson_title, score=p.score)
        for p in timeline
    ]
    history += [
        HistoryItem(type="lesson_validated", at=x.validated_at, title=x.title)
        for x in lessons
        if x.validated_at is not None
    ]
    per_day: dict[Any, int] = defaultdict(int)
    for r in d.reviews:
        if r["user_id"] == student_id:
            per_day[r["reviewed_at"].date()] += 1
    history += [
        HistoryItem(
            type="reviews",
            at=datetime.combine(day, datetime.min.time(), tzinfo=now.tzinfo),
            title=str(n),
        )
        for day, n in per_day.items()
    ]
    history += [
        HistoryItem(type="level", at=e.occurred_at, title=f"{e.from_level} → {e.to_level}")
        for e in levels
        if e.kind == "change"
    ]
    history.sort(key=lambda h: h.at, reverse=True)
    return StudentFollowOut(
        student=row,
        class_id=cls.id,
        class_name=cls.name,
        lessons=lessons,
        timeline=timeline,
        frequent_errors=_errors(d, now - timedelta(days=90), {student_id}),
        notions_to_review=to_review,
        level_history=levels,
        history=history[:50],
    )


async def _classes_followed(session: AsyncSession, principal: Principal) -> list[SchoolClass]:
    if principal.role.value == "teacher":
        ids = await scope.teacher_class_ids(session, principal)
        if not ids:
            return []
        query = select(SchoolClass).where(SchoolClass.id.in_(ids))
    else:
        query = select(SchoolClass).where(
            SchoolClass.school_id == scope.school_id_of(principal),
            SchoolClass.status == "active",
        )
    return list((await session.scalars(query.order_by(SchoolClass.name))).all())


DASHBOARD_CACHE_SECONDS = 60


async def _cached_class_follow(
    session: AsyncSession, cls: SchoolClass, now: datetime
) -> ClassFollowOut:
    """KI-030: the dashboard reuses each class's aggregates for a minute. Only the figures are
    cached: which classes the caller may follow is decided afresh on every request, and the
    class page itself is always computed live."""
    key = f"follow:class:{cls.id}"
    redis = get_redis()
    try:
        cached = await redis.get(key)
    except RedisError:
        cached = None
    if cached:
        return ClassFollowOut.model_validate_json(cached)
    out, _ = await _class_follow(session, cls, now)
    with contextlib.suppress(RedisError):
        await redis.set(key, out.model_dump_json(), ex=DASHBOARD_CACHE_SECONDS)
    return out


async def dashboard(session: AsyncSession, principal: Principal) -> FollowDashboardOut:
    """REQ-TCH-001 (teacher: their classes) and REQ-ADM-006 (school admin: every active
    class) — Parcours 1 aggregates only."""
    now = utcnow()
    classes: list[DashboardClass] = []
    alerts: list[DashboardAlert] = []
    notions: dict[uuid.UUID, NotionRow] = {}
    for cls in await _classes_followed(session, principal):
        out = await _cached_class_follow(session, cls, now)
        classes.append(
            DashboardClass(
                id=cls.id,
                name=cls.name,
                language_code=cls.language_code,
                cefr_level=cls.cefr_level,
                students=len(out.students),
                avg_score_30d=out.avg_score_30d,
                active_students_7d=out.active_students_7d,
                lessons_needing_attention=sum(
                    1
                    for lesson in out.lessons
                    if lesson.students_attempted
                    and lesson.avg_score is not None
                    and lesson.avg_score < 70
                ),
            )
        )
        alerts += [
            DashboardAlert(
                class_id=cls.id,
                class_name=cls.name,
                student_id=s.id,
                first_name=s.first_name,
                last_name=s.last_name,
                type=s.alert,
            )
            for s in out.students
            if s.alert
        ]
        for n in out.difficult_notions[:3]:
            notions.setdefault(n.notion_id, n)
    order = {"low_score": 0, "inactive": 1}
    alerts.sort(key=lambda a: (order.get(a.type, 9), a.class_name, a.last_name))
    return FollowDashboardOut(
        classes=classes, alerts=alerts[:20], difficult_notions=list(notions.values())[:6]
    )
