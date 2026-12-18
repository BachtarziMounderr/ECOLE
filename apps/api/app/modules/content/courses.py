"""Courses: creation, scope, publication, archiving, copy of a library course, assignment to
classes and groups, library grants (REQ-CNT-001 to 010, 016)."""

import uuid
from typing import Any

from sqlalchemy import and_, delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError, forbidden, not_found
from app.core.ids import uuid7
from app.core.pagination import Page, decode_cursor, page_of
from app.modules.content import access
from app.modules.content.models import (
    ContentScope,
    Course,
    CourseAssignment,
    Exercise,
    ExerciseNotion,
    ExerciseUsage,
    Lesson,
    LessonBlock,
    PublicationStatus,
    ReviewStatus,
    SchoolLibraryAccess,
)
from app.modules.content.schemas import (
    AssignmentIn,
    AssignmentOut,
    CourseCreate,
    CourseDetail,
    CoursePatch,
    CourseSummary,
    LessonSummary,
    LibraryCourse,
    LibraryIn,
)
from app.modules.identity.models import User, UserRole
from app.modules.organization.models import (
    ClassGroup,
    ClassStatus,
    ClassTeacher,
    SchoolClass,
    TeacherPermission,
)
from app.modules.platform.models import Language
from app.modules.school import scope as school_scope
from app.modules.schools.models import School


async def _audit(
    session: AsyncSession,
    principal: Principal,
    action: str,
    course: Course,
    metadata: dict[str, Any] | None = None,
) -> None:
    await audit(
        session,
        action,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=course.school_id,
        target_type="course",
        target_id=course.id,
        metadata=metadata,
    )


async def language_available(
    session: AsyncSession, principal: Principal, code: str, *, global_scope: bool
) -> None:
    if global_scope:
        ok = await session.scalar(
            select(exists().where(Language.code == code, Language.is_active.is_(True)))
        )
    else:
        ok = await school_scope.school_language_active(
            session, school_scope.school_id_of(principal), code
        )
    if not ok:
        raise AppError(422, "language_unavailable", "Cette langue n'est pas proposée.")


# --- summaries ----------------------------------------------------------------------------


async def _owner_names(session: AsyncSession, owner_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not owner_ids:
        return {}
    rows = await session.execute(
        select(User.id, User.first_name, User.last_name).where(User.id.in_(owner_ids))
    )
    return {r.id: f"{r.first_name} {r.last_name}" for r in rows}


async def summaries(
    session: AsyncSession, principal: Principal, courses: list[Course]
) -> list[CourseSummary]:
    if not courses:
        return []
    ids = [c.id for c in courses]
    lessons = dict(
        (
            await session.execute(
                select(Lesson.course_id, func.count())
                .where(Lesson.course_id.in_(ids), Lesson.status != PublicationStatus.ARCHIVED)
                .group_by(Lesson.course_id)
            )
        ).all()
    )
    assignment_filter = [CourseAssignment.course_id.in_(ids)]
    if principal.role == UserRole.TEACHER:
        assignment_filter.append(
            CourseAssignment.class_id.in_(await school_scope.teacher_class_ids(session, principal))
        )
    assignments = dict(
        (
            await session.execute(
                select(CourseAssignment.course_id, func.count())
                .where(*assignment_filter)
                .group_by(CourseAssignment.course_id)
            )
        ).all()
    )
    names = await _owner_names(session, {c.owner_id for c in courses if c.school_id is not None})
    return [
        CourseSummary(
            id=c.id,
            scope=c.scope,
            school_id=c.school_id,
            owner_id=c.owner_id,
            owner_name=names.get(c.owner_id),
            language_code=c.language_code,
            cefr_level=c.cefr_level,
            title=c.title,
            description=c.description,
            sequential_unlock=c.sequential_unlock,
            status=c.status,
            source_course_id=c.source_course_id,
            lesson_count=lessons.get(c.id, 0),
            assignment_count=assignments.get(c.id, 0),
            can_edit=access.can_edit(principal, c),
            published_at=c.published_at,
            updated_at=c.updated_at,
        )
        for c in courses
    ]


async def lesson_summaries(session: AsyncSession, lessons: list[Lesson]) -> list[LessonSummary]:
    if not lessons:
        return []
    ids = [lesson.id for lesson in lessons]
    blocks = dict(
        (
            await session.execute(
                select(LessonBlock.lesson_id, func.count())
                .where(LessonBlock.lesson_id.in_(ids))
                .group_by(LessonBlock.lesson_id)
            )
        ).all()
    )
    exercises = dict(
        (
            await session.execute(
                select(Exercise.lesson_id, func.count())
                .where(Exercise.lesson_id.in_(ids), Exercise.review_status != ReviewStatus.ARCHIVED)
                .group_by(Exercise.lesson_id)
            )
        ).all()
    )
    assessments = dict(
        (
            await session.execute(
                select(Exercise.lesson_id, func.count())
                .where(
                    Exercise.lesson_id.in_(ids),
                    Exercise.usage == ExerciseUsage.ASSESSMENT,
                    Exercise.review_status == ReviewStatus.PUBLISHED,
                )
                .group_by(Exercise.lesson_id)
            )
        ).all()
    )
    return [
        LessonSummary(
            id=lesson.id,
            position=lesson.position,
            title=lesson.title,
            objective=lesson.objective,
            estimated_minutes=lesson.estimated_minutes,
            status=lesson.status,
            block_count=blocks.get(lesson.id, 0),
            exercise_count=exercises.get(lesson.id, 0),
            published_assessment_count=assessments.get(lesson.id, 0),
        )
        for lesson in lessons
    ]


async def detail(session: AsyncSession, principal: Principal, course: Course) -> CourseDetail:
    (summary,) = await summaries(session, principal, [course])
    lessons = list(
        (
            await session.execute(
                select(Lesson)
                .where(Lesson.course_id == course.id)
                .order_by(Lesson.position, Lesson.id)
            )
        ).scalars()
    )
    return CourseDetail(**summary.model_dump(), lessons=await lesson_summaries(session, lessons))


# --- listing and creation -----------------------------------------------------------------


def _visible(principal: Principal) -> Any:
    if principal.role == UserRole.SUPER_ADMIN:
        return Course.scope == ContentScope.GLOBAL
    school_id = school_scope.school_id_of(principal)
    library = and_(
        Course.scope == ContentScope.GLOBAL,
        Course.status == PublicationStatus.PUBLISHED,
        exists().where(
            SchoolLibraryAccess.course_id == Course.id,
            SchoolLibraryAccess.school_id == school_id,
        ),
    )
    if principal.role == UserRole.SCHOOL_ADMIN:
        return or_(Course.school_id == school_id, library)
    return or_(
        and_(Course.school_id == school_id, Course.owner_id == principal.user_id),
        and_(
            Course.school_id == school_id,
            Course.scope == ContentScope.SCHOOL,
            Course.status == PublicationStatus.PUBLISHED,
        ),
        library,
    )


async def list_courses(
    session: AsyncSession,
    principal: Principal,
    *,
    limit: int,
    cursor: str | None,
    scope: ContentScope | None,
    language: str | None,
    level: str | None,
    status: PublicationStatus | None,
    mine: bool,
    q: str | None,
) -> Page[CourseSummary]:
    stmt = select(Course).where(_visible(principal)).order_by(Course.id.desc()).limit(limit + 1)
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(Course.id < after)
    if scope is not None:
        stmt = stmt.where(Course.scope == scope)
    if language:
        stmt = stmt.where(Course.language_code == language)
    if level:
        stmt = stmt.where(Course.cefr_level == level)
    if status is not None:
        stmt = stmt.where(Course.status == status)
    if mine:
        stmt = stmt.where(Course.owner_id == principal.user_id)
    if q:
        stmt = stmt.where(Course.title.ilike(f"%{q.strip()}%"))
    courses = list((await session.execute(stmt)).scalars().all())
    items = await summaries(session, principal, courses[:limit])
    return page_of(items, limit, courses[limit - 1].id if len(courses) > limit else None)


def _creation_scope(principal: Principal, requested: ContentScope | None) -> ContentScope:
    match principal.role:
        case UserRole.SUPER_ADMIN:
            allowed, default = {ContentScope.GLOBAL}, ContentScope.GLOBAL
        case UserRole.SCHOOL_ADMIN:
            allowed, default = {ContentScope.SCHOOL, ContentScope.CLASS}, ContentScope.SCHOOL
        case UserRole.TEACHER:
            allowed = {ContentScope.CLASS}
            if principal.has_permission(access.PUBLISH_SCHOOL):
                allowed.add(ContentScope.SCHOOL)
            default = ContentScope.CLASS
        case _:
            raise forbidden()
    chosen = requested or default
    if chosen not in allowed:
        raise forbidden("scope_not_allowed", "Vous ne pouvez pas créer de contenu à ce niveau.")
    return chosen


async def create_course(
    session: AsyncSession, principal: Principal, body: CourseCreate
) -> CourseDetail:
    scope = _creation_scope(principal, body.scope)
    is_global = scope == ContentScope.GLOBAL
    await language_available(session, principal, body.language_code, global_scope=is_global)
    course = Course(
        id=uuid7(),
        scope=scope,
        school_id=None if is_global else school_scope.school_id_of(principal),
        owner_id=principal.user_id,
        language_code=body.language_code,
        cefr_level=body.cefr_level,
        title=body.title,
        description=body.description,
        sequential_unlock=body.sequential_unlock,
        status=PublicationStatus.DRAFT,
    )
    session.add(course)
    await session.flush()
    await _audit(session, principal, "content.course_created", course, {"scope": scope.value})
    await session.refresh(course)
    return await detail(session, principal, course)


async def _owner_class_ids(session: AsyncSession, owner_id: uuid.UUID) -> set[uuid.UUID]:
    rows = await session.execute(
        select(ClassTeacher.class_id)
        .join(SchoolClass, SchoolClass.id == ClassTeacher.class_id)
        .where(ClassTeacher.teacher_id == owner_id, SchoolClass.status == ClassStatus.ACTIVE)
    )
    return set(rows.scalars().all())


async def patch_course(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID, body: CoursePatch
) -> CourseDetail:
    course = await access.editable_course(session, principal, course_id)
    fields = body.model_fields_set
    if "title" in fields and body.title is not None:
        course.title = body.title
    if "description" in fields:
        course.description = body.description
    if "sequential_unlock" in fields and body.sequential_unlock is not None:
        course.sequential_unlock = body.sequential_unlock
    if "cefr_level" in fields and body.cefr_level is not None:
        course.cefr_level = body.cefr_level
    if body.scope is not None and body.scope != course.scope.value:
        if course.scope == ContentScope.GLOBAL or not principal.has_permission(
            TeacherPermission.CONTENT_PUBLISH_SCHOOL
        ):
            raise forbidden("scope_not_allowed", "Vous ne pouvez pas changer la portée.")
        target = ContentScope(body.scope)
        if target == ContentScope.CLASS:
            # A class course is only ever assigned to its owner's own classes (REQ-CNT-008).
            assigned = set(
                (
                    await session.execute(
                        select(CourseAssignment.class_id).where(
                            CourseAssignment.course_id == course.id
                        )
                    )
                ).scalars()
            )
            if assigned - await _owner_class_ids(session, course.owner_id):
                raise AppError(
                    409,
                    "course_assigned_elsewhere",
                    "Ce cours est affecté à des classes d'autres enseignants.",
                )
        await _audit(
            session,
            principal,
            "content.course_scope_changed",
            course,
            {"old": course.scope.value, "new": target.value},
        )
        course.scope = target
    await session.flush()
    await session.refresh(course)
    return await detail(session, principal, course)


async def archive_course(session: AsyncSession, principal: Principal, course_id: uuid.UUID) -> None:
    course = await access.editable_course(session, principal, course_id)
    if course.status != PublicationStatus.ARCHIVED:
        course.status = PublicationStatus.ARCHIVED
        await _audit(session, principal, "content.course_archived", course)


async def publish_course(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> CourseDetail:
    """A course is publishable when every lesson that is not archived has content and at least
    one published assessment exercise (REQ-CNT-011). Its draft lessons are published too."""
    course = await access.editable_course(session, principal, course_id)
    lessons = list(
        (
            await session.execute(
                select(Lesson)
                .where(Lesson.course_id == course.id, Lesson.status != PublicationStatus.ARCHIVED)
                .order_by(Lesson.position)
            )
        ).scalars()
    )
    problems: list[dict[str, str]] = []
    if not lessons:
        problems.append(
            {"field": "lessons", "code": "no_lessons", "message": "Ajoutez au moins une leçon."}
        )
    for summary in await lesson_summaries(session, lessons):
        if summary.block_count == 0:
            problems.append(
                {
                    "field": str(summary.id),
                    "code": "no_content",
                    "message": f"« {summary.title} » n'a aucun contenu.",
                }
            )
        if summary.published_assessment_count == 0:
            problems.append(
                {
                    "field": str(summary.id),
                    "code": "no_assessment",
                    "message": f"« {summary.title} » n'a aucun exercice d'évaluation publié.",
                }
            )
    if problems:
        raise AppError(
            409, "not_publishable", "Le cours n'est pas encore publiable.", errors=problems
        )
    for lesson in lessons:
        lesson.status = PublicationStatus.PUBLISHED
    course.status = PublicationStatus.PUBLISHED
    course.published_at = utcnow()
    await _audit(session, principal, "content.course_published", course)
    await session.flush()
    await session.refresh(course)
    return await detail(session, principal, course)


async def copy_to_school(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> CourseDetail:
    """« Dupliquer pour mon école » (REQ-CNT-005): a deep copy the school owns; the library
    original is never modified."""
    if not principal.is_staff:
        raise forbidden()
    source = await access.readable_course(session, principal, course_id)
    if source.scope != ContentScope.GLOBAL:
        raise not_found()
    scope = (
        ContentScope.SCHOOL
        if principal.has_permission(TeacherPermission.CONTENT_PUBLISH_SCHOOL)
        else ContentScope.CLASS
    )
    await language_available(session, principal, source.language_code, global_scope=False)
    school_id = school_scope.school_id_of(principal)
    copy = Course(
        id=uuid7(),
        scope=scope,
        school_id=school_id,
        owner_id=principal.user_id,
        language_code=source.language_code,
        cefr_level=source.cefr_level,
        title=source.title,
        description=source.description,
        sequential_unlock=source.sequential_unlock,
        status=PublicationStatus.DRAFT,
        source_course_id=source.id,
    )
    session.add(copy)
    await session.flush()  # no ORM relationships: insert parents before children
    lessons = (
        await session.execute(
            select(Lesson).where(
                Lesson.course_id == source.id, Lesson.status != PublicationStatus.ARCHIVED
            )
        )
    ).scalars()
    for lesson in list(lessons):
        new_lesson = Lesson(
            id=uuid7(),
            course_id=copy.id,
            school_id=school_id,
            position=lesson.position,
            title=lesson.title,
            objective=lesson.objective,
            estimated_minutes=lesson.estimated_minutes,
            status=PublicationStatus.DRAFT,
        )
        session.add(new_lesson)
        await session.flush()
        blocks = (
            await session.execute(select(LessonBlock).where(LessonBlock.lesson_id == lesson.id))
        ).scalars()
        for block in list(blocks):
            session.add(
                LessonBlock(
                    id=uuid7(),
                    lesson_id=new_lesson.id,
                    school_id=school_id,
                    position=block.position,
                    kind=block.kind,
                    body=dict(block.body),
                )
            )
        exercises = (
            await session.execute(
                select(Exercise).where(
                    Exercise.lesson_id == lesson.id,
                    Exercise.review_status != ReviewStatus.ARCHIVED,
                )
            )
        ).scalars()
        for exercise in list(exercises):
            new_exercise = Exercise(
                id=uuid7(),
                lesson_id=new_lesson.id,
                school_id=school_id,
                usage=exercise.usage,
                type=exercise.type,
                skill=exercise.skill,
                prompt=dict(exercise.prompt),
                answer_key=dict(exercise.answer_key),
                difficulty=exercise.difficulty,
                points=exercise.points,
                origin=exercise.origin,
                review_status=exercise.review_status,
                position=exercise.position,
                source_excerpt=exercise.source_excerpt,
            )
            session.add(new_exercise)
            await session.flush()
            notion_ids = (
                await session.execute(
                    select(ExerciseNotion.notion_id).where(
                        ExerciseNotion.exercise_id == exercise.id
                    )
                )
            ).scalars()
            for notion_id in list(notion_ids):  # library notions are global, readable by all
                session.add(
                    ExerciseNotion(
                        exercise_id=new_exercise.id, notion_id=notion_id, school_id=school_id
                    )
                )
    await session.flush()
    await _audit(
        session, principal, "content.course_copied", copy, {"source_course_id": str(source.id)}
    )
    await session.refresh(copy)
    return await detail(session, principal, copy)


# --- assignments --------------------------------------------------------------------------


async def _assignment_outs(
    session: AsyncSession, assignments: list[CourseAssignment]
) -> list[AssignmentOut]:
    class_names = dict(
        (
            await session.execute(
                select(SchoolClass.id, SchoolClass.name).where(
                    SchoolClass.id.in_({a.class_id for a in assignments})
                )
            )
        ).all()
    )
    group_ids = {a.group_id for a in assignments if a.group_id is not None}
    group_names = (
        dict(
            (
                await session.execute(
                    select(ClassGroup.id, ClassGroup.name).where(ClassGroup.id.in_(group_ids))
                )
            ).all()
        )
        if group_ids
        else {}
    )
    return [
        AssignmentOut(
            id=a.id,
            course_id=a.course_id,
            class_id=a.class_id,
            class_name=class_names.get(a.class_id, ""),
            group_id=a.group_id,
            group_name=group_names.get(a.group_id) if a.group_id else None,
            assigned_by=a.assigned_by,
            assigned_at=a.assigned_at,
        )
        for a in assignments
    ]


async def list_assignments(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID
) -> list[AssignmentOut]:
    course = await access.readable_course(session, principal, course_id)
    stmt = select(CourseAssignment).where(
        CourseAssignment.course_id == course.id,
        CourseAssignment.school_id == school_scope.school_id_of(principal),
    )
    if principal.role == UserRole.TEACHER:
        stmt = stmt.where(
            CourseAssignment.class_id.in_(await school_scope.teacher_class_ids(session, principal))
        )
    rows = list((await session.execute(stmt.order_by(CourseAssignment.assigned_at))).scalars())
    return await _assignment_outs(session, rows)


async def assign(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID, body: AssignmentIn
) -> AssignmentOut:
    course = await access.readable_course(session, principal, course_id)
    cls = await school_scope.class_in_scope(session, principal, body.class_id)
    school_scope.require_active_class(cls)
    if course.scope == ContentScope.CLASS and cls.id not in await _owner_class_ids(
        session, course.owner_id
    ):
        # A teacher's own content only goes to that teacher's classes (REQ-CNT-008).
        raise forbidden(
            "class_course_owner_only",
            "Ce cours personnel ne peut être affecté qu'aux classes de son auteur.",
        )
    if course.status == PublicationStatus.ARCHIVED:
        raise AppError(409, "course_archived", "Ce cours est archivé.")
    if course.language_code != cls.language_code:
        raise AppError(
            409, "language_mismatch", "La langue du cours diffère de celle de la classe."
        )
    group = await school_scope.group_of_class(session, cls, body.group_id)
    duplicate = await session.scalar(
        select(
            exists().where(
                CourseAssignment.course_id == course.id,
                CourseAssignment.class_id == cls.id,
                (
                    CourseAssignment.group_id.is_(None)
                    if group is None
                    else CourseAssignment.group_id == group.id
                ),
            )
        )
    )
    if duplicate:
        raise AppError(409, "already_assigned", "Ce cours est déjà affecté à cette classe.")
    assignment = CourseAssignment(
        id=uuid7(),
        school_id=cls.school_id,
        course_id=course.id,
        class_id=cls.id,
        group_id=group.id if group else None,
        assigned_by=principal.user_id,
        assigned_at=utcnow(),
    )
    session.add(assignment)
    await session.flush()
    await audit(
        session,
        "content.course_assigned",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=cls.school_id,
        target_type="course",
        target_id=course.id,
        metadata={"class_id": str(cls.id), "group_id": str(group.id) if group else None},
    )
    (out,) = await _assignment_outs(session, [assignment])
    return out


async def unassign(session: AsyncSession, principal: Principal, assignment_id: uuid.UUID) -> None:
    assignment = await session.get(CourseAssignment, assignment_id)
    if assignment is None or assignment.school_id != school_scope.school_id_of(principal):
        raise not_found()
    await school_scope.class_in_scope(session, principal, assignment.class_id)
    await session.delete(assignment)
    await audit(
        session,
        "content.course_unassigned",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=assignment.school_id,
        target_type="course",
        target_id=assignment.course_id,
        metadata={"class_id": str(assignment.class_id)},
    )


# --- library grants (super-admin, REQ-CNT-002) --------------------------------------------


async def library_of(session: AsyncSession, school_id: uuid.UUID) -> list[LibraryCourse]:
    if await session.get(School, school_id) is None:
        raise not_found()
    granted = set(
        (
            await session.execute(
                select(SchoolLibraryAccess.course_id).where(
                    SchoolLibraryAccess.school_id == school_id
                )
            )
        ).scalars()
    )
    courses = (
        await session.execute(
            select(Course)
            .where(Course.scope == ContentScope.GLOBAL)
            .order_by(Course.language_code, Course.cefr_level, Course.title)
        )
    ).scalars()
    return [
        LibraryCourse(
            id=c.id,
            title=c.title,
            language_code=c.language_code,
            cefr_level=c.cefr_level,
            status=c.status,
            granted=c.id in granted,
        )
        for c in courses
    ]


async def set_library(
    session: AsyncSession, principal: Principal, school_id: uuid.UUID, body: LibraryIn
) -> list[LibraryCourse]:
    if await session.get(School, school_id) is None:
        raise not_found()
    wanted = set(body.course_ids)
    if wanted:
        known = set(
            (
                await session.execute(
                    select(Course.id).where(
                        Course.id.in_(wanted), Course.scope == ContentScope.GLOBAL
                    )
                )
            ).scalars()
        )
        if unknown := wanted - known:
            raise AppError(
                422,
                "unknown_course",
                "Seuls des cours de la bibliothèque globale peuvent être mis à disposition.",
                errors=[
                    {"field": "course_ids", "code": "unknown", "message": str(i)} for i in unknown
                ],
            )
    current = set(
        (
            await session.execute(
                select(SchoolLibraryAccess.course_id).where(
                    SchoolLibraryAccess.school_id == school_id
                )
            )
        ).scalars()
    )
    removed, added = current - wanted, wanted - current
    if removed:
        await session.execute(
            delete(SchoolLibraryAccess).where(
                SchoolLibraryAccess.school_id == school_id,
                SchoolLibraryAccess.course_id.in_(removed),
            )
        )
    for course_id in added:
        session.add(
            SchoolLibraryAccess(
                course_id=course_id,
                school_id=school_id,
                granted_by=principal.user_id,
                granted_at=utcnow(),
            )
        )
    if removed or added:
        await audit(
            session,
            "content.library_updated",
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            school_id=school_id,
            target_type="school",
            target_id=school_id,
            metadata={"added": sorted(map(str, added)), "removed": sorted(map(str, removed))},
        )
    await session.flush()
    return await library_of(session, school_id)
