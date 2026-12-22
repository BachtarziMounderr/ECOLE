"""What a learner sees of the content (REQ-CNT-007, REQ-CNT-021, DEC-008, DEC-067).

A course is visible when it is published and assigned to a class (or one of its groups) where
the learner is actively enrolled, in a school where their membership is active. The database
enforces it (``learner_read`` policies); every query here repeats the rule explicitly, so a
policy mistake alone never exposes content. Answer keys never leave the server.
"""

import random
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.errors import AppError, not_found
from app.domain.presentation import present
from app.domain.unlocking import unlocked_lessons
from app.modules.content import documents
from app.modules.content.models import (
    BlockKind,
    ContentScope,
    Course,
    CourseAssignment,
    Document,
    Exercise,
    ExerciseType,
    ExerciseUsage,
    Lesson,
    LessonBlock,
    PublicationStatus,
    ReviewStatus,
)
from app.modules.content.schemas import BlockOut
from app.modules.learning.models import LearnerLanguage, LessonProgress, LessonStatus
from app.modules.organization.models import (
    ClassEnrollment,
    ClassStatus,
    EnrollmentStatus,
    GroupMember,
    SchoolClass,
)
from app.modules.platform.settings_store import load_pedagogy_settings
from app.modules.schools.models import School

# --- schemas --------------------------------------------------------------------------------


class LearnerCourse(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    language_code: str
    cefr_level: str
    school_id: uuid.UUID | None  # None: the platform library (autonomous learner, DEC-009)
    school_name: str
    lesson_count: int
    sequential_unlock: bool
    validated_count: int = 0
    progress_pct: int = 0  # validated lessons / published lessons
    # The learner's classes this course is followed in (« Mes cours »); empty for the library.
    class_ids: list[uuid.UUID] = Field(default_factory=list)


LessonState = Literal["locked", "available", "in_progress", "validated", "needs_reinforcement"]


class LearnerLessonSummary(BaseModel):
    id: uuid.UUID
    position: int
    title: str
    objective: str
    estimated_minutes: int | None
    exercise_count: int
    unlocked: bool
    status: LessonState = "available"
    best_score: float | None = None


class LearnerCourseDetail(LearnerCourse):
    lessons: list[LearnerLessonSummary]


class LearnerExercise(BaseModel):
    """The exercise as asked: no answer key, no explanation (both stay server-side)."""

    id: uuid.UUID
    position: int
    type: str
    usage: str
    skill: str
    points: int
    prompt: dict[str, Any]


class LearnerProgress(BaseModel):
    status: LessonState
    best_score: float | None
    last_score: float | None
    attempts: int


class LearnerAssessmentInfo(BaseModel):
    """`assessment`: the exercises the author marked for the assessment; `all`: none marked,
    every gradable exercise counts; `none`: nothing to grade, the lesson is completed by
    reading it."""

    mode: Literal["assessment", "all", "none"]
    exercise_count: int
    pass_threshold: float


class LearnerDocument(BaseModel):
    id: uuid.UUID
    original_filename: str
    page_count: int


class LearnerLesson(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    language_code: str
    title: str
    objective: str
    estimated_minutes: int | None
    blocks: list[BlockOut]
    exercises: list[LearnerExercise]
    documents: list[LearnerDocument]
    next_lesson_id: uuid.UUID | None
    progress: LearnerProgress
    assessment: LearnerAssessmentInfo


class LearnerDownloadUrl(BaseModel):
    url: str
    expires_at: datetime


# --- visibility -----------------------------------------------------------------------------


def _visible_assignment(principal: Principal) -> Any:
    """SQL condition on ``CourseAssignment``: the learner's active enrolment (and group)."""
    enrolled = exists(
        select(1)
        .select_from(ClassEnrollment)
        .join(SchoolClass, SchoolClass.id == ClassEnrollment.class_id)
        .where(
            ClassEnrollment.class_id == CourseAssignment.class_id,
            ClassEnrollment.user_id == principal.user_id,
            ClassEnrollment.status == EnrollmentStatus.ACTIVE,
            SchoolClass.status == ClassStatus.ACTIVE,
        )
    )
    in_group = or_(
        CourseAssignment.group_id.is_(None),
        exists(
            select(1).where(
                GroupMember.group_id == CourseAssignment.group_id,
                GroupMember.user_id == principal.user_id,
            )
        ),
    )
    return and_(CourseAssignment.school_id.in_(principal.student_school_ids), enrolled, in_group)


LIBRARY_NAME = "Bibliothèque Lingua AI"


async def _library_courses(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID | None
) -> list[tuple[Course, uuid.UUID | None, str]]:
    """An autonomous learner (no active school) follows the published global courses of
    their languages at their level, when Parcours 1 is on for that language (DEC-009).
    The `learner_library` RLS policy enforces the same rule in the database."""
    query = (
        select(Course)
        .join(
            LearnerLanguage,
            and_(
                LearnerLanguage.user_id == principal.user_id,
                LearnerLanguage.language_code == Course.language_code,
                LearnerLanguage.level == Course.cefr_level,
            ),
        )
        .where(
            Course.scope == ContentScope.GLOBAL,
            Course.status == PublicationStatus.PUBLISHED,
            LearnerLanguage.archived_at.is_(None),
            LearnerLanguage.path_school_enabled.is_(True),
        )
        .order_by(Course.language_code, Course.title, Course.id)
    )
    if course_id is not None:
        query = query.where(Course.id == course_id)
    return [(course, None, LIBRARY_NAME) for course in (await session.scalars(query)).all()]


async def _visible_courses(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID | None = None
) -> list[tuple[Course, uuid.UUID | None, str]]:
    """Visible courses with the school they are followed in (first assignment wins)."""
    if not principal.student_school_ids:
        return await _library_courses(session, principal, course_id)
    query = (
        select(Course, CourseAssignment.school_id, School.name)
        .join(CourseAssignment, CourseAssignment.course_id == Course.id)
        .join(School, School.id == CourseAssignment.school_id)
        .where(Course.status == PublicationStatus.PUBLISHED, _visible_assignment(principal))
        .order_by(School.name, Course.title, Course.id, CourseAssignment.assigned_at)
    )
    if course_id is not None:
        query = query.where(Course.id == course_id)
    seen: set[uuid.UUID] = set()
    result: list[tuple[Course, uuid.UUID | None, str]] = []
    for course, school_id, school_name in (await session.execute(query)).all():
        if course.id not in seen:
            seen.add(course.id)
            result.append((course, school_id, school_name))
    return result


async def _published_lessons(session: AsyncSession, course_id: uuid.UUID) -> list[Lesson]:
    rows = await session.scalars(
        select(Lesson)
        .where(Lesson.course_id == course_id, Lesson.status == PublicationStatus.PUBLISHED)
        .order_by(Lesson.position, Lesson.id)
    )
    return list(rows.all())


async def _progress(
    session: AsyncSession, principal: Principal, lesson_ids: list[uuid.UUID]
) -> dict[uuid.UUID, LessonProgress]:
    if not lesson_ids:
        return {}
    rows = await session.scalars(
        select(LessonProgress).where(
            LessonProgress.user_id == principal.user_id, LessonProgress.lesson_id.in_(lesson_ids)
        )
    )
    return {row.lesson_id: row for row in rows.all()}


async def _unlocked(
    session: AsyncSession, principal: Principal, course: Course, lessons: list[Lesson]
) -> set[uuid.UUID]:
    progress = await _progress(session, principal, [lesson.id for lesson in lessons])
    passed = {
        lesson_id for lesson_id, row in progress.items() if row.status == LessonStatus.VALIDATED
    }
    return unlocked_lessons(
        [lesson.id for lesson in lessons], passed=passed, sequential=course.sequential_unlock
    )


async def _exercise_counts(
    session: AsyncSession, lesson_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    if not lesson_ids:
        return {}
    rows = await session.execute(
        select(Exercise.lesson_id, func.count())
        .where(Exercise.lesson_id.in_(lesson_ids), Exercise.review_status == ReviewStatus.PUBLISHED)
        .group_by(Exercise.lesson_id)
    )
    return {lesson_id: n for lesson_id, n in rows.all() if lesson_id is not None}


def _state(unlocked: bool, row: LessonProgress | None) -> LessonState:
    if row is not None:
        return row.status.value
    return "available" if unlocked else "locked"


def _course_out(
    course: Course, school_id: uuid.UUID | None, school_name: str, lessons: int
) -> dict[str, Any]:
    return {
        "id": course.id,
        "title": course.title,
        "description": course.description,
        "language_code": course.language_code,
        "cefr_level": course.cefr_level,
        "school_id": school_id,
        "school_name": school_name,
        "lesson_count": lessons,
        "sequential_unlock": course.sequential_unlock,
    }


# --- use cases ------------------------------------------------------------------------------


async def list_courses(
    session: AsyncSession, principal: Principal, *, language: str | None = None
) -> list[LearnerCourse]:
    visible = [
        item
        for item in await _visible_courses(session, principal)
        if language is None or item[0].language_code == language
    ]
    if not visible:
        return []
    counts = dict(
        (
            await session.execute(
                select(Lesson.course_id, func.count())
                .where(
                    Lesson.course_id.in_([c.id for c, _, _ in visible]),
                    Lesson.status == PublicationStatus.PUBLISHED,
                )
                .group_by(Lesson.course_id)
            )
        ).all()
    )
    validated = dict(
        (
            await session.execute(
                select(Lesson.course_id, func.count())
                .join(LessonProgress, LessonProgress.lesson_id == Lesson.id)
                .where(
                    Lesson.course_id.in_([c.id for c, _, _ in visible]),
                    Lesson.status == PublicationStatus.PUBLISHED,
                    LessonProgress.user_id == principal.user_id,
                    LessonProgress.status == LessonStatus.VALIDATED,
                )
                .group_by(Lesson.course_id)
            )
        ).all()
    )
    classes: dict[uuid.UUID, list[uuid.UUID]] = {}
    if principal.student_school_ids:
        for course_id, class_id in (
            await session.execute(
                select(CourseAssignment.course_id, CourseAssignment.class_id)
                .where(
                    CourseAssignment.course_id.in_([c.id for c, _, _ in visible]),
                    _visible_assignment(principal),
                )
                .order_by(CourseAssignment.assigned_at)
            )
        ).all():
            if class_id not in classes.setdefault(course_id, []):
                classes[course_id].append(class_id)
    out = []
    for course, school_id, name in visible:
        total, done = counts.get(course.id, 0), validated.get(course.id, 0)
        out.append(
            LearnerCourse(
                **_course_out(course, school_id, name, total),
                validated_count=done,
                progress_pct=round(100 * done / total) if total else 0,
                class_ids=classes.get(course.id, []),
            )
        )
    return out


async def get_course(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> LearnerCourseDetail:
    visible = await _visible_courses(session, principal, course_id)
    if not visible:
        raise not_found()
    course, school_id, school_name = visible[0]
    lessons = await _published_lessons(session, course.id)
    unlocked = await _unlocked(session, principal, course, lessons)
    counts = await _exercise_counts(session, [lesson.id for lesson in lessons])
    progress = await _progress(session, principal, [lesson.id for lesson in lessons])
    done = sum(1 for row in progress.values() if row.status == LessonStatus.VALIDATED)
    return LearnerCourseDetail(
        **_course_out(course, school_id, school_name, len(lessons)),
        validated_count=done,
        progress_pct=round(100 * done / len(lessons)) if lessons else 0,
        lessons=[
            LearnerLessonSummary(
                id=lesson.id,
                position=index,
                title=lesson.title,
                objective=lesson.objective,
                estimated_minutes=lesson.estimated_minutes,
                exercise_count=counts.get(lesson.id, 0),
                unlocked=lesson.id in unlocked,
                status=_state(lesson.id in unlocked, progress.get(lesson.id)),
                best_score=row.best_score if (row := progress.get(lesson.id)) else None,
            )
            for index, lesson in enumerate(lessons)
        ],
    )


@dataclass(frozen=True)
class OpenLesson:
    course: Course
    lesson: Lesson
    lessons: list[Lesson]  # the course's published lessons, in order
    school_id: uuid.UUID | None  # school the course is followed in; None for the library

    @property
    def next_lesson_id(self) -> uuid.UUID | None:
        ids = [item.id for item in self.lessons]
        index = ids.index(self.lesson.id)
        return ids[index + 1] if index + 1 < len(ids) else None


async def open_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> OpenLesson:
    """The lesson if the learner may open it now: 404 when not visible, 423 when locked."""
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None or lesson.status != PublicationStatus.PUBLISHED:
        raise not_found()
    visible = await _visible_courses(session, principal, lesson.course_id)
    if not visible:
        raise not_found()
    course, school_id = visible[0][0], visible[0][1]
    lessons = await _published_lessons(session, course.id)
    if lesson.id not in await _unlocked(session, principal, course, lessons):
        raise AppError(
            423,
            "lesson_locked",
            "Cette leçon s'ouvrira quand vous aurez réussi l'évaluation de la leçon précédente.",
        )
    return OpenLesson(course, lesson, lessons, school_id)


async def published_exercises(session: AsyncSession, lesson_id: uuid.UUID) -> list[Exercise]:
    rows = await session.scalars(
        select(Exercise)
        .where(Exercise.lesson_id == lesson_id, Exercise.review_status == ReviewStatus.PUBLISHED)
        .order_by(Exercise.position, Exercise.id)
    )
    return list(rows.all())


@dataclass(frozen=True)
class ExerciseSets:
    practice: list[Exercise]  # shown in the lesson, answered one by one with feedback
    assessment: list[Exercise]  # graded together; counts for the 70 % threshold
    mode: Literal["assessment", "all", "none"]


def exercise_sets(exercises: list[Exercise]) -> ExerciseSets:
    """Assessment = exercises marked `assessment`; when the author marked none, every gradable
    exercise (all but flashcards) counts. Assessment-only exercises are never served before
    the assessment, so their answers cannot be learned beforehand (DEC-069)."""
    gradable = [e for e in exercises if e.type != ExerciseType.FLASHCARD]
    marked = [e for e in gradable if e.usage == ExerciseUsage.ASSESSMENT]
    practice = [e for e in exercises if e.usage != ExerciseUsage.ASSESSMENT]
    if marked:
        return ExerciseSets(practice, marked, "assessment")
    if gradable:
        return ExerciseSets(practice, gradable, "all")
    return ExerciseSets(practice, [], "none")


def learner_exercise(exercise: Exercise, position: int, rng: random.Random) -> LearnerExercise:
    """What the learner receives: the prompt, shuffled where order would reveal the answer."""
    return LearnerExercise(
        id=exercise.id,
        position=position,
        type=exercise.type.value,
        usage=exercise.usage.value,
        skill=exercise.skill.value,
        points=exercise.points,
        prompt=present(exercise.type.value, exercise.prompt, rng),
    )


_rng = random.SystemRandom()


async def get_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> LearnerLesson:
    opened = await open_lesson(session, principal, lesson_id)
    course, lesson = opened.course, opened.lesson
    blocks = (
        await session.scalars(
            select(LessonBlock)
            .where(LessonBlock.lesson_id == lesson.id)
            .order_by(LessonBlock.position, LessonBlock.id)
        )
    ).all()
    sets = exercise_sets(await published_exercises(session, lesson.id))
    row = (await _progress(session, principal, [lesson.id])).get(lesson.id)
    threshold = (await load_pedagogy_settings(session)).lesson_pass_threshold
    doc_ids = [
        uuid.UUID(str(b.body["document_id"])) for b in blocks if b.kind == BlockKind.DOCUMENT
    ]
    docs = (
        (await session.scalars(select(Document).where(Document.id.in_(doc_ids)))).all()
        if doc_ids
        else []
    )
    return LearnerLesson(
        id=lesson.id,
        course_id=course.id,
        course_title=course.title,
        language_code=course.language_code,
        title=lesson.title,
        objective=lesson.objective,
        estimated_minutes=lesson.estimated_minutes,
        blocks=[
            BlockOut(id=b.id, lesson_id=b.lesson_id, position=b.position, kind=b.kind, body=b.body)
            for b in blocks
        ],
        exercises=[learner_exercise(e, i, _rng) for i, e in enumerate(sets.practice)],
        documents=[
            LearnerDocument(id=d.id, original_filename=d.original_filename, page_count=d.page_count)
            for d in docs
        ],
        next_lesson_id=opened.next_lesson_id,
        progress=LearnerProgress(
            status=_state(True, row),
            best_score=row.best_score if row else None,
            last_score=row.last_score if row else None,
            attempts=row.attempts if row else 0,
        ),
        assessment=LearnerAssessmentInfo(
            mode=sets.mode, exercise_count=len(sets.assessment), pass_threshold=threshold
        ),
    )


async def document_url(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> LearnerDownloadUrl:
    """A PDF is reachable only through an open lesson that shows it."""
    lesson_ids = (
        await session.scalars(
            select(LessonBlock.lesson_id).where(
                LessonBlock.kind == BlockKind.DOCUMENT,
                LessonBlock.body["document_id"].astext == str(document_id),
            )
        )
    ).all()
    for lesson_id in lesson_ids:
        try:
            await open_lesson(session, principal, lesson_id)
        except AppError:
            continue
        doc = await session.get(Document, document_id)
        if doc is not None:
            return LearnerDownloadUrl(**documents.download_url(doc))
    raise not_found()
