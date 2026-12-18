"""Who may see and edit which content (RBAC_MATRIX §3, REQ-CNT-001 to 010).

Visibility (authors' side; learners use the learning routes, Phase 6B):
- super-admin: the global library only;
- school admin: every `school` and `class` course of their school, plus the published global
  courses made available to the school;
- teacher: their own `class` courses, the `school` courses of their school that are published
  or their own, plus the published global courses made available to the school.

Editing: global → super-admin; school → the school admin, or its owner while they still hold
`content.publish_school`; class → its owner only (a teacher's own content stays theirs, §11)
or the school admin, who moderates every content of the school (REQ-ADM-005).

Out of sight = 404; visible but not editable = 403. RLS isolates schools underneath."""

import uuid

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.errors import forbidden, not_found
from app.modules.content.models import (
    ContentScope,
    Course,
    Exercise,
    Lesson,
    LessonBlock,
    PublicationStatus,
    SchoolLibraryAccess,
)
from app.modules.identity.models import UserRole
from app.modules.organization.models import TeacherPermission

PUBLISH_SCHOOL = TeacherPermission.CONTENT_PUBLISH_SCHOOL


async def library_granted(
    session: AsyncSession, course_id: uuid.UUID, school_id: uuid.UUID
) -> bool:
    found = await session.scalar(
        select(
            exists().where(
                SchoolLibraryAccess.course_id == course_id,
                SchoolLibraryAccess.school_id == school_id,
            )
        )
    )
    return bool(found)


async def can_read(session: AsyncSession, principal: Principal, course: Course) -> bool:
    if principal.role == UserRole.SUPER_ADMIN:
        return course.scope == ContentScope.GLOBAL
    if not principal.is_staff or principal.school_id is None:
        return False
    if course.scope == ContentScope.GLOBAL:
        return course.status == PublicationStatus.PUBLISHED and await library_granted(
            session, course.id, principal.school_id
        )
    if course.school_id != principal.school_id:
        return False
    if principal.role == UserRole.SCHOOL_ADMIN:
        return True
    if course.owner_id == principal.user_id:
        return True
    return course.scope == ContentScope.SCHOOL and course.status == PublicationStatus.PUBLISHED


def can_edit(principal: Principal, course: Course) -> bool:
    """Only meaningful for a course the principal can read."""
    if course.scope == ContentScope.GLOBAL:
        return principal.role == UserRole.SUPER_ADMIN
    if principal.school_id is None or course.school_id != principal.school_id:
        return False
    if principal.role == UserRole.SCHOOL_ADMIN:
        return True
    if principal.role != UserRole.TEACHER or course.owner_id != principal.user_id:
        return False
    return course.scope == ContentScope.CLASS or principal.has_permission(PUBLISH_SCHOOL)


async def readable_course(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> Course:
    course = await session.get(Course, course_id)
    if course is None or not await can_read(session, principal, course):
        raise not_found()
    return course


async def editable_course(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> Course:
    course = await readable_course(session, principal, course_id)
    if not can_edit(principal, course):
        raise forbidden()
    return course


async def readable_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> tuple[Lesson, Course]:
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None:
        raise not_found()
    course = await readable_course(session, principal, lesson.course_id)
    # A learner-facing reader would also hide archived lessons; authors still see them.
    return lesson, course


async def editable_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> tuple[Lesson, Course]:
    lesson, course = await readable_lesson(session, principal, lesson_id)
    if not can_edit(principal, course):
        raise forbidden()
    return lesson, course


async def editable_block(
    session: AsyncSession, principal: Principal, block_id: uuid.UUID
) -> tuple[LessonBlock, Lesson, Course]:
    block = await session.get(LessonBlock, block_id)
    if block is None:
        raise not_found()
    lesson, course = await editable_lesson(session, principal, block.lesson_id)
    return block, lesson, course


async def editable_exercise(
    session: AsyncSession, principal: Principal, exercise_id: uuid.UUID
) -> tuple[Exercise, Lesson, Course]:
    exercise = await session.get(Exercise, exercise_id)
    if exercise is None or exercise.lesson_id is None:  # placement items are not authored here
        raise not_found()
    lesson, course = await editable_lesson(session, principal, exercise.lesson_id)
    return exercise, lesson, course
