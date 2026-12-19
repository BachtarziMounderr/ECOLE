"""The learner's progress and history (Phase 12, §31, §32). Owner data only (RLS owner
policies + `user_id` filters); everything is computed by the backend from stored events."""

import base64
import json
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import Text, and_, cast, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError, not_found
from app.domain.follow import mean, regularity_pct, week_start, week_starts
from app.modules.communication.models import (
    ERROR_CATEGORIES,
    Conversation,
    ConversationStatus,
    MessageFeedback,
    Situation,
)
from app.modules.content.models import Course, Exercise, Lesson, Notion, Skill
from app.modules.learning.models import (
    AssessmentAttempt,
    AttemptStatus,
    ExerciseAttempt,
    LearnerLanguage,
    LessonProgress,
    LessonStatus,
)
from app.modules.memory.models import (
    LearnerNotion,
    NotionLapse,
    NotionSource,
    NotionStatus,
    ReviewEvent,
    SourceType,
)
from app.modules.platform.models import Language
from app.modules.progress.models import LevelChange
from app.modules.progress.service import LevelChangeOut, active_reinforcement

WEEKS = 12
ERROR_RATIO = 0.5

# --- schemas ----------------------------------------------------------------------------------


class PathOne(BaseModel):
    lessons_validated: int
    lessons_attempted: int
    avg_score: float | None


class PathTwo(BaseModel):
    conversations: int
    avg_score: float | None


class NotionCounts(BaseModel):
    total: int
    mastered: int
    to_review: int


class Regularity(BaseModel):
    active_days_30d: int
    review_days_30d: int
    reviews_done_30d: int
    overdue: int
    regularity_pct: float | None


class LanguageProgress(BaseModel):
    language_code: str
    name_fr: str
    level: str | None
    reinforcement_level: str | None
    p1: PathOne
    p2: PathTwo
    notions: NotionCounts
    regularity: Regularity


class ProgressOverviewOut(BaseModel):
    languages: list[LanguageProgress]
    lessons_validated: int
    conversations: int
    notions_mastered: int
    active_days_30d: int


class SkillOut(BaseModel):
    skill: Skill
    attempts: int
    success_pct: float | None


class NotionItem(BaseModel):
    learner_notion_id: uuid.UUID
    front: str
    kind: str
    status: NotionStatus
    due_at: datetime | None


class ResultItem(BaseModel):
    type: Literal["assessment", "conversation"]
    title: str
    score: float | None
    passed: bool | None
    at: datetime
    link_id: uuid.UUID


class WeekOut(BaseModel):
    week: str
    p1_avg: float | None
    p2_avg: float | None
    reviews: int
    notions_learned: int


class LanguageDetailOut(BaseModel):
    summary: LanguageProgress
    by_skill: list[SkillOut]
    mastered: list[NotionItem]
    to_review: list[NotionItem]
    results: list[ResultItem]
    weekly: list[WeekOut]
    level_history: list[LevelChangeOut]


HistoryType = Literal[
    "lesson",
    "exercise",
    "assessment",
    "review",
    "error",
    "notion_learned",
    "notion_forgotten",
    "correction",
    "conversation",
    "level_change",
]
HISTORY_TYPES: tuple[str, ...] = HistoryType.__args__  # type: ignore[attr-defined]


class HistoryEntry(BaseModel):
    id: str
    type: HistoryType
    occurred_at: datetime
    language_code: str
    title: str
    detail: str | None = None
    score: float | None = None
    link_id: uuid.UUID | None = None


class HistoryPage(BaseModel):
    items: list[HistoryEntry]
    next_cursor: str | None


# --- summary ----------------------------------------------------------------------------------


async def _languages(session: AsyncSession, user_id: uuid.UUID) -> list[tuple[Any, str]]:
    rows = await session.execute(
        select(LearnerLanguage, Language.name_fr)
        .join(Language, Language.code == LearnerLanguage.language_code)
        .where(LearnerLanguage.user_id == user_id, LearnerLanguage.archived_at.is_(None))
        .order_by(LearnerLanguage.started_at)
    )
    return [(ll, name) for ll, name in rows.all()]


async def _summary(
    session: AsyncSession, user_id: uuid.UUID, language: LearnerLanguage, name: str
) -> LanguageProgress:
    lang = language.language_code
    now = utcnow()
    month = now - timedelta(days=30)
    lessons = (
        await session.execute(
            select(LessonProgress.status, LessonProgress.best_score)
            .join(Lesson, Lesson.id == LessonProgress.lesson_id)
            .join(Course, Course.id == Lesson.course_id)
            .where(LessonProgress.user_id == user_id, Course.language_code == lang)
        )
    ).all()
    scores = [b for _, b in lessons if b is not None]
    convs = (
        await session.scalars(
            select(Conversation.score).where(
                Conversation.user_id == user_id,
                Conversation.language_code == lang,
                Conversation.status == ConversationStatus.COMPLETED,
            )
        )
    ).all()
    notions = (
        await session.execute(
            select(LearnerNotion.status, LearnerNotion.due_at).where(
                LearnerNotion.user_id == user_id, LearnerNotion.language_code == lang
            )
        )
    ).all()
    to_review = sum(
        1
        for status, due in notions
        if status != NotionStatus.SUSPENDED
        and (status == NotionStatus.FRAGILE or (due is not None and due <= now))
    )
    overdue = sum(
        1
        for status, due in notions
        if status != NotionStatus.SUSPENDED and due is not None and due <= now - timedelta(days=1)
    )
    review_times = (
        await session.scalars(
            select(ReviewEvent.reviewed_at)
            .join(LearnerNotion, LearnerNotion.id == ReviewEvent.learner_notion_id)
            .where(
                ReviewEvent.user_id == user_id,
                LearnerNotion.language_code == lang,
                ReviewEvent.reviewed_at >= month,
            )
        )
    ).all()
    exercise_times = (
        await session.scalars(
            select(ExerciseAttempt.answered_at)
            .join(Exercise, Exercise.id == ExerciseAttempt.exercise_id)
            .join(Lesson, Lesson.id == Exercise.lesson_id)
            .join(Course, Course.id == Lesson.course_id)
            .where(
                ExerciseAttempt.user_id == user_id,
                Course.language_code == lang,
                ExerciseAttempt.answered_at >= month,
            )
        )
    ).all()
    conversation_times = (
        await session.scalars(
            select(Conversation.last_activity_at).where(
                Conversation.user_id == user_id,
                Conversation.language_code == lang,
                Conversation.last_activity_at >= month,
                Conversation.user_turns > 0,
            )
        )
    ).all()
    days = {t.date() for t in [*review_times, *exercise_times, *conversation_times]}
    return LanguageProgress(
        language_code=lang,
        name_fr=name,
        level=language.level,
        reinforcement_level=active_reinforcement(language, now),
        p1=PathOne(
            lessons_validated=sum(1 for s, _ in lessons if s == LessonStatus.VALIDATED),
            lessons_attempted=len(scores),
            avg_score=mean(scores),
        ),
        p2=PathTwo(conversations=len(convs), avg_score=mean(s for s in convs if s is not None)),
        notions=NotionCounts(
            total=sum(1 for s, _ in notions if s != NotionStatus.SUSPENDED),
            mastered=sum(1 for s, _ in notions if s == NotionStatus.MASTERED),
            to_review=to_review,
        ),
        regularity=Regularity(
            active_days_30d=len(days),
            review_days_30d=len({t.date() for t in review_times}),
            reviews_done_30d=len(review_times),
            overdue=overdue,
            regularity_pct=regularity_pct(len(review_times), overdue),
        ),
    )


async def overview(session: AsyncSession, principal: Principal) -> ProgressOverviewOut:
    """REQ-PROG-001/002: all languages together, then each language."""
    out = [
        await _summary(session, principal.user_id, ll, name)
        for ll, name in await _languages(session, principal.user_id)
    ]
    return ProgressOverviewOut(
        languages=out,
        lessons_validated=sum(x.p1.lessons_validated for x in out),
        conversations=sum(x.p2.conversations for x in out),
        notions_mastered=sum(x.notions.mastered for x in out),
        active_days_30d=max((x.regularity.active_days_30d for x in out), default=0),
    )


# --- one language -----------------------------------------------------------------------------


def _item(ln: LearnerNotion, n: Notion) -> NotionItem:
    return NotionItem(
        learner_notion_id=ln.id,
        front=n.front,
        kind=n.kind.value,
        status=ln.status,
        due_at=ln.due_at,
    )


async def language_detail(
    session: AsyncSession, principal: Principal, lang: str
) -> LanguageDetailOut:
    user_id = principal.user_id
    found = [x for x in await _languages(session, user_id) if x[0].language_code == lang]
    if not found:
        raise not_found()
    language, name = found[0]
    now = utcnow()
    summary = await _summary(session, user_id, language, name)

    # REQ-PROG-003: success per skill over 30 rolling days (exercise answers).
    skills = (
        await session.execute(
            select(Exercise.skill, func.count(), func.avg(ExerciseAttempt.score))
            .join(ExerciseAttempt, ExerciseAttempt.exercise_id == Exercise.id)
            .join(Lesson, Lesson.id == Exercise.lesson_id)
            .join(Course, Course.id == Lesson.course_id)
            .where(
                ExerciseAttempt.user_id == user_id,
                ExerciseAttempt.score.is_not(None),
                ExerciseAttempt.answered_at >= now - timedelta(days=30),
                Course.language_code == lang,
            )
            .group_by(Exercise.skill)
        )
    ).all()
    by = {skill: (count, avg) for skill, count, avg in skills}
    by_skill = [
        SkillOut(
            skill=skill,
            attempts=by[skill][0] if skill in by else 0,
            success_pct=round(100 * float(by[skill][1]), 1) if skill in by else None,
        )
        for skill in Skill
    ]

    rows = (
        await session.execute(
            select(LearnerNotion, Notion)
            .join(Notion, Notion.id == LearnerNotion.notion_id)
            .where(LearnerNotion.user_id == user_id, LearnerNotion.language_code == lang)
            .order_by(Notion.front)
        )
    ).all()
    mastered = [_item(ln, n) for ln, n in rows if ln.status == NotionStatus.MASTERED][:100]
    to_review = sorted(
        (
            _item(ln, n)
            for ln, n in rows
            if ln.status != NotionStatus.SUSPENDED
            and (ln.status == NotionStatus.FRAGILE or (ln.due_at is not None and ln.due_at <= now))
        ),
        key=lambda x: (x.status != NotionStatus.FRAGILE, x.due_at or now),
    )[:100]

    since = now - timedelta(weeks=WEEKS)
    assessments = (
        await session.execute(
            select(AssessmentAttempt, Lesson.title)
            .join(Lesson, Lesson.id == AssessmentAttempt.lesson_id)
            .join(Course, Course.id == Lesson.course_id)
            .where(
                AssessmentAttempt.user_id == user_id,
                AssessmentAttempt.status == AttemptStatus.SCORED,
                AssessmentAttempt.submitted_at.is_not(None),
                Course.language_code == lang,
            )
            .order_by(AssessmentAttempt.submitted_at.desc())
        )
    ).all()
    conversations = (
        await session.execute(
            select(Conversation, Situation.title_fr)
            .outerjoin(Situation, Situation.id == Conversation.situation_id)
            .where(
                Conversation.user_id == user_id,
                Conversation.language_code == lang,
                Conversation.status == ConversationStatus.COMPLETED,
                Conversation.ended_at.is_not(None),
            )
            .order_by(Conversation.ended_at.desc())
        )
    ).all()
    results = [
        ResultItem(
            type="assessment",
            title=title,
            score=a.score,
            passed=a.passed,
            at=a.submitted_at,
            link_id=a.lesson_id,
        )
        for a, title in assessments[:30]
    ] + [
        ResultItem(
            type="conversation",
            title=title or "Conversation",
            score=c.score,
            passed=None,
            at=c.ended_at,
            link_id=c.id,
        )
        for c, title in conversations[:30]
    ]
    results.sort(key=lambda r: r.at, reverse=True)

    # REQ-PROG-008: evolution over the last 12 weeks.
    p1: dict[Any, list[float]] = defaultdict(list)
    p2: dict[Any, list[float]] = defaultdict(list)
    for a, _ in assessments:
        if a.submitted_at is not None and a.submitted_at >= since and a.score is not None:
            p1[week_start(a.submitted_at)].append(a.score)
    for c, _ in conversations:
        if c.ended_at and c.ended_at >= since and c.score is not None:
            p2[week_start(c.ended_at)].append(c.score)
    reviews: dict[Any, int] = defaultdict(int)
    for (at,) in (
        await session.execute(
            select(ReviewEvent.reviewed_at)
            .join(LearnerNotion, LearnerNotion.id == ReviewEvent.learner_notion_id)
            .where(
                ReviewEvent.user_id == user_id,
                LearnerNotion.language_code == lang,
                ReviewEvent.reviewed_at >= since,
            )
        )
    ).all():
        reviews[week_start(at)] += 1
    learned: dict[Any, int] = defaultdict(int)
    for ln, _ in rows:
        if ln.first_seen_at >= since:
            learned[week_start(ln.first_seen_at)] += 1
    weekly = [
        WeekOut(
            week=w.isoformat(),
            p1_avg=mean(p1[w]),
            p2_avg=mean(p2[w]),
            reviews=reviews[w],
            notions_learned=learned[w],
        )
        for w in week_starts(now, WEEKS)
    ]
    changes = (
        await session.scalars(
            select(LevelChange)
            .where(LevelChange.user_id == user_id, LevelChange.language_code == lang)
            .order_by(LevelChange.changed_at.desc())
        )
    ).all()
    return LanguageDetailOut(
        summary=summary,
        by_skill=by_skill,
        mastered=mastered,
        to_review=to_review,
        results=results[:40],
        weekly=weekly,
        level_history=[
            LevelChangeOut(
                from_level=c.from_level,
                to_level=c.to_level,
                reason=c.reason.value,
                changed_at=c.changed_at,
            )
            for c in changes
        ],
    )


# --- history ----------------------------------------------------------------------------------


def _encode(at: datetime, key: str) -> str:
    raw = json.dumps({"at": at.isoformat(), "key": key}).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        at = datetime.fromisoformat(data["at"])
        if at.tzinfo is None:  # only cursors we issued: always timezone-aware
            raise ValueError("naive cursor")
        return at, str(data["key"])
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError(422, "invalid_cursor", "Curseur invalide.") from exc


def _before(col: Any, id_col: Any, cursor: tuple[datetime, str] | None, kind: str) -> Any:
    """Keyset on (occurred_at, kind:id), most recent first."""
    if cursor is None:
        return true()
    at, key = cursor
    # Byte order ("C" collation) so that SQL and Python agree on the tie-break.
    entry_id = func.concat(kind, ":", cast(id_col, Text)).collate("C")
    return or_(col < at, and_(col == at, entry_id < key))


async def history(
    session: AsyncSession,
    principal: Principal,
    *,
    language: str | None,
    types: list[str] | None,
    cursor: str | None,
    limit: int,
) -> HistoryPage:
    """REQ-HIST-001/003: one chronological feed of the ten kinds of events of §32, filtered by
    language and type, keyset-paginated."""
    user_id = principal.user_id
    wanted = set(types or HISTORY_TYPES)
    after = _decode(cursor) if cursor else None
    take = limit + 1
    entries: list[HistoryEntry] = []

    def lang_filter(col: Any) -> Any:
        return col == language if language else true()

    async def fetch(kind: str, query: Any) -> list[Any]:
        return list((await session.execute(query.limit(take))).all())

    lesson_lang = (
        select(
            Lesson.id.label("lid"), Lesson.title.label("ltitle"), Course.language_code.label("lc")
        )
        .join(Course, Course.id == Lesson.course_id)
        .subquery()
    )
    if "lesson" in wanted:
        for lp, title, lc in await fetch(
            "lesson",
            select(LessonProgress, lesson_lang.c.ltitle, lesson_lang.c.lc)
            .join(lesson_lang, lesson_lang.c.lid == LessonProgress.lesson_id)
            .where(
                LessonProgress.user_id == user_id,
                LessonProgress.validated_at.is_not(None),
                lang_filter(lesson_lang.c.lc),
                _before(LessonProgress.validated_at, LessonProgress.id, after, "lesson"),
            )
            .order_by(LessonProgress.validated_at.desc(), LessonProgress.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"lesson:{lp.id}",
                    type="lesson",
                    occurred_at=lp.validated_at,
                    language_code=lc,
                    title=title,
                    score=lp.best_score,
                    link_id=lp.lesson_id,
                )
            )
    if "assessment" in wanted:
        for a, title, lc in await fetch(
            "assessment",
            select(AssessmentAttempt, lesson_lang.c.ltitle, lesson_lang.c.lc)
            .join(lesson_lang, lesson_lang.c.lid == AssessmentAttempt.lesson_id)
            .where(
                AssessmentAttempt.user_id == user_id,
                AssessmentAttempt.status == AttemptStatus.SCORED,
                AssessmentAttempt.submitted_at.is_not(None),
                lang_filter(lesson_lang.c.lc),
                _before(AssessmentAttempt.submitted_at, AssessmentAttempt.id, after, "assessment"),
            )
            .order_by(AssessmentAttempt.submitted_at.desc(), AssessmentAttempt.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"assessment:{a.id}",
                    type="assessment",
                    occurred_at=a.submitted_at,
                    language_code=lc,
                    title=title,
                    detail="passed" if a.passed else "failed",
                    score=a.score,
                    link_id=a.lesson_id,
                )
            )
    # Exercises: a failed answer (< 50 %) is an "error", the others are "exercise".
    for kind, failed in (("exercise", False), ("error", True)):
        if kind not in wanted:
            continue
        cond = (
            ExerciseAttempt.score < ERROR_RATIO if failed else ExerciseAttempt.score >= ERROR_RATIO
        )
        for ea, title, lc in await fetch(
            kind,
            select(ExerciseAttempt, lesson_lang.c.ltitle, lesson_lang.c.lc)
            .join(Exercise, Exercise.id == ExerciseAttempt.exercise_id)
            .join(lesson_lang, lesson_lang.c.lid == Exercise.lesson_id)
            .where(
                ExerciseAttempt.user_id == user_id,
                ExerciseAttempt.score.is_not(None),
                ExerciseAttempt.assessment_attempt_id.is_(None),
                cond,
                lang_filter(lesson_lang.c.lc),
                _before(ExerciseAttempt.answered_at, ExerciseAttempt.id, after, kind),
            )
            .order_by(ExerciseAttempt.answered_at.desc(), ExerciseAttempt.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"{kind}:{ea.id}",
                    type=kind,
                    occurred_at=ea.answered_at,
                    language_code=lc,
                    title=title,
                    detail="exercise",
                    score=round(100 * ea.score, 1),
                    link_id=ea.exercise_id,
                )
            )
    if "error" in wanted:
        for fb, lc, conv_title in await fetch(
            "error",
            select(MessageFeedback, Conversation.language_code, Situation.title_fr)
            .join(Conversation, Conversation.id == MessageFeedback.conversation_id)
            .outerjoin(Situation, Situation.id == Conversation.situation_id)
            .where(
                MessageFeedback.user_id == user_id,
                MessageFeedback.category.in_(ERROR_CATEGORIES),
                lang_filter(Conversation.language_code),
                _before(MessageFeedback.created_at, MessageFeedback.id, after, "error"),
            )
            .order_by(MessageFeedback.created_at.desc(), MessageFeedback.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"error:{fb.id}",
                    type="error",
                    occurred_at=fb.created_at,
                    language_code=lc,
                    title=f"{fb.original_span} → {fb.correction or ''}".strip(),
                    detail=conv_title or "conversation",
                    link_id=fb.conversation_id,
                )
            )
    notion_lang = (
        select(
            LearnerNotion.id.label("lnid"),
            LearnerNotion.language_code.label("lc"),
            Notion.front.label("front"),
        )
        .join(Notion, Notion.id == LearnerNotion.notion_id)
        .where(LearnerNotion.user_id == user_id)
        .subquery()
    )
    if "review" in wanted:
        for ev, lc, front in await fetch(
            "review",
            select(ReviewEvent, notion_lang.c.lc, notion_lang.c.front)
            .join(notion_lang, notion_lang.c.lnid == ReviewEvent.learner_notion_id)
            .where(
                ReviewEvent.user_id == user_id,
                lang_filter(notion_lang.c.lc),
                _before(ReviewEvent.reviewed_at, ReviewEvent.id, after, "review"),
            )
            .order_by(ReviewEvent.reviewed_at.desc(), ReviewEvent.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"review:{ev.id}",
                    type="review",
                    occurred_at=ev.reviewed_at,
                    language_code=lc,
                    title=front,
                    detail=f"{ev.source.value}:{ev.outcome}",
                    link_id=ev.learner_notion_id,
                )
            )
    if "notion_learned" in wanted:
        for ln, front in await fetch(
            "notion_learned",
            select(LearnerNotion, Notion.front)
            .join(Notion, Notion.id == LearnerNotion.notion_id)
            .where(
                LearnerNotion.user_id == user_id,
                lang_filter(LearnerNotion.language_code),
                _before(LearnerNotion.first_seen_at, LearnerNotion.id, after, "notion_learned"),
            )
            .order_by(LearnerNotion.first_seen_at.desc(), LearnerNotion.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"notion_learned:{ln.id}",
                    type="notion_learned",
                    occurred_at=ln.first_seen_at,
                    language_code=ln.language_code,
                    title=front,
                    link_id=ln.id,
                )
            )
    if "notion_forgotten" in wanted:
        for lapse, lc, front in await fetch(
            "notion_forgotten",
            select(NotionLapse, notion_lang.c.lc, notion_lang.c.front)
            .join(notion_lang, notion_lang.c.lnid == NotionLapse.learner_notion_id)
            .where(
                NotionLapse.user_id == user_id,
                lang_filter(notion_lang.c.lc),
                _before(NotionLapse.occurred_at, NotionLapse.id, after, "notion_forgotten"),
            )
            .order_by(NotionLapse.occurred_at.desc(), NotionLapse.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"notion_forgotten:{lapse.id}",
                    type="notion_forgotten",
                    occurred_at=lapse.occurred_at,
                    language_code=lc,
                    title=front,
                    link_id=lapse.learner_notion_id,
                )
            )
    if "correction" in wanted:
        for src, lc, front in await fetch(
            "correction",
            select(NotionSource, notion_lang.c.lc, notion_lang.c.front)
            .join(notion_lang, notion_lang.c.lnid == NotionSource.learner_notion_id)
            .where(
                NotionSource.user_id == user_id,
                NotionSource.source_type.in_((SourceType.CORRECTION, SourceType.CONVERSATION)),
                lang_filter(notion_lang.c.lc),
                _before(NotionSource.created_at, NotionSource.id, after, "correction"),
            )
            .order_by(NotionSource.created_at.desc(), NotionSource.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"correction:{src.id}",
                    type="correction",
                    occurred_at=src.created_at,
                    language_code=lc,
                    title=front,
                    detail=src.path.value,
                    link_id=src.learner_notion_id,
                )
            )
    if "conversation" in wanted:
        for c, title in await fetch(
            "conversation",
            select(Conversation, Situation.title_fr)
            .outerjoin(Situation, Situation.id == Conversation.situation_id)
            .where(
                Conversation.user_id == user_id,
                Conversation.ended_at.is_not(None),
                Conversation.status == ConversationStatus.COMPLETED,
                lang_filter(Conversation.language_code),
                _before(Conversation.ended_at, Conversation.id, after, "conversation"),
            )
            .order_by(Conversation.ended_at.desc(), Conversation.id.desc()),
        ):
            entries.append(
                HistoryEntry(
                    id=f"conversation:{c.id}",
                    type="conversation",
                    occurred_at=c.ended_at,
                    language_code=c.language_code,
                    title=title or "Conversation",
                    score=c.score,
                    link_id=c.id,
                )
            )
    if "level_change" in wanted:
        for ch in (
            await session.scalars(
                select(LevelChange)
                .where(
                    LevelChange.user_id == user_id,
                    lang_filter(LevelChange.language_code),
                    _before(LevelChange.changed_at, LevelChange.id, after, "level_change"),
                )
                .order_by(LevelChange.changed_at.desc(), LevelChange.id.desc())
                .limit(take)
            )
        ).all():
            entries.append(
                HistoryEntry(
                    id=f"level_change:{ch.id}",
                    type="level_change",
                    occurred_at=ch.changed_at,
                    language_code=ch.language_code,
                    title=f"{ch.from_level} → {ch.to_level}",
                    detail=ch.reason.value,
                )
            )
    entries.sort(key=lambda e: (e.occurred_at, e.id.encode()), reverse=True)
    page = entries[:limit]
    more = len(entries) > limit
    return HistoryPage(
        items=page,
        next_cursor=_encode(page[-1].occurred_at, page[-1].id) if more and page else None,
    )
