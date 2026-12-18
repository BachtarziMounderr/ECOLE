"""What a learner sees of the content (REQ-CNT-007, REQ-CNT-021, DEC-008, DEC-067).

A course is visible when it is published and assigned to a class (or one of its groups) where
the learner is actively enrolled, in a school where their membership is active. The database
enforces it (``learner_read`` policies); every query here repeats the rule explicitly, so a
policy mistake alone never exposes content. Answer keys never leave the server.
"""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.errors import AppError, not_found
from app.domain.unlocking import unlocked_lessons
from app.modules.content import documents
from app.modules.content.models import (
    BlockKind,
    Course,
    CourseAssignment,
    Document,
    Exercise,
    Lesson,
    LessonBlock,
    PublicationStatus,
    ReviewStatus,
)
from app.modules.content.schemas import BlockOut
from app.modules.organization.models import (
    ClassEnrollment,
    ClassStatus,
    EnrollmentStatus,
    GroupMember,
    SchoolClass,
)
from app.modules.schools.models import School

# --- schemas --------------------------------------------------------------------------------


class LearnerCourse(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    language_code: str
    cefr_level: str
    school_id: uuid.UUID
    school_name: str
    lesson_count: int
    sequential_unlock: bool


class LearnerLessonSummary(BaseModel):
    id: uuid.UUID
    position: int
    title: str
    objective: str
    estimated_minutes: int | None
    exercise_count: int
    unlocked: bool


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


async def _visible_courses(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID | None = None
) -> list[tuple[Course, uuid.UUID, str]]:
    """Visible courses with the school they are followed in (first assignment wins)."""
    if not principal.student_school_ids:
        return []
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
    result: list[tuple[Course, uuid.UUID, str]] = []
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


async def _passed_lessons(
    _session: AsyncSession, _principal: Principal, _course_id: uuid.UUID
) -> set[uuid.UUID]:
    """Lessons whose evaluation the learner passed. Evaluations arrive in Phase 8: none yet."""
    return set()


async def _unlocked(
    session: AsyncSession, principal: Principal, course: Course, lessons: list[Lesson]
) -> set[uuid.UUID]:
    passed = await _passed_lessons(session, principal, course.id)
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


def _course_out(
    course: Course, school_id: uuid.UUID, school_name: str, lessons: int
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
    return [
        LearnerCourse(**_course_out(course, school_id, name, counts.get(course.id, 0)))
        for course, school_id, name in visible
    ]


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
    return LearnerCourseDetail(
        **_course_out(course, school_id, school_name, len(lessons)),
        lessons=[
            LearnerLessonSummary(
                id=lesson.id,
                position=index,
                title=lesson.title,
                objective=lesson.objective,
                estimated_minutes=lesson.estimated_minutes,
                exercise_count=counts.get(lesson.id, 0),
                unlocked=lesson.id in unlocked,
            )
            for index, lesson in enumerate(lessons)
        ],
    )


async def _open_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> tuple[Course, Lesson, list[Lesson]]:
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None or lesson.status != PublicationStatus.PUBLISHED:
        raise not_found()
    visible = await _visible_courses(session, principal, lesson.course_id)
    if not visible:
        raise not_found()
    course = visible[0][0]
    lessons = await _published_lessons(session, course.id)
    if lesson.id not in await _unlocked(session, principal, course, lessons):
        raise AppError(
            423,
            "lesson_locked",
            "Cette leçon s'ouvrira quand vous aurez réussi l'évaluation de la leçon précédente.",
        )
    return course, lesson, lessons


async def get_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> LearnerLesson:
    course, lesson, lessons = await _open_lesson(session, principal, lesson_id)
    blocks = (
        await session.scalars(
            select(LessonBlock)
            .where(LessonBlock.lesson_id == lesson.id)
            .order_by(LessonBlock.position, LessonBlock.id)
        )
    ).all()
    exercises = (
        await session.scalars(
            select(Exercise)
            .where(
                Exercise.lesson_id == lesson.id, Exercise.review_status == ReviewStatus.PUBLISHED
            )
            .order_by(Exercise.position, Exercise.id)
        )
    ).all()
    doc_ids = [
        uuid.UUID(str(b.body["document_id"])) for b in blocks if b.kind == BlockKind.DOCUMENT
    ]
    docs = (
        (await session.scalars(select(Document).where(Document.id.in_(doc_ids)))).all()
        if doc_ids
        else []
    )
    ids = [item.id for item in lessons]
    index = ids.index(lesson.id)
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
        exercises=[
            LearnerExercise(
                id=e.id,
                position=i,
                type=e.type.value,
                usage=e.usage.value,
                skill=e.skill.value,
                points=e.points,
                prompt=e.prompt,
            )
            for i, e in enumerate(exercises)
        ],
        documents=[
            LearnerDocument(id=d.id, original_filename=d.original_filename, page_count=d.page_count)
            for d in docs
        ],
        next_lesson_id=ids[index + 1] if index + 1 < len(ids) else None,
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
            await _open_lesson(session, principal, lesson_id)
        except AppError:
            continue
        doc = await session.get(Document, document_id)
        if doc is not None:
            return LearnerDownloadUrl(**documents.download_url(doc))
    raise not_found()
