"""Teachers, classes, groups and assignments of a school (§29, §40). School admin only,
except reading the classes a teacher is assigned to."""

import uuid
from collections import defaultdict

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal, elevated
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.pagination import Page, decode_cursor, page_of
from app.modules.identity.accounts import create_invited_account, reissue_temporary_password
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.identity.service import revoke_all_sessions
from app.modules.organization.models import (
    ClassEnrollment,
    ClassGroup,
    ClassStatus,
    ClassTeacher,
    EnrollmentStatus,
    GroupMember,
    JoinedVia,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
    TeacherPermission,
    TeacherPermissionGrant,
)
from app.modules.platform.models import Language
from app.modules.school import scope
from app.modules.school.enrollment import enroll, leave_class
from app.modules.school.schemas import (
    ClassCreate,
    ClassOut,
    ClassPatch,
    ClassRef,
    GroupOut,
    PersonIn,
    StudentInClass,
    TeacherClassCreate,
    TeacherOut,
    TeacherPatch,
    TeacherRef,
)
from app.modules.schools.models import SchoolLanguage

# --- teachers ---------------------------------------------------------------------------------


async def _teacher_or_404(session: AsyncSession, principal: Principal, user_id: uuid.UUID) -> User:
    user = await session.get(User, user_id)
    if (
        user is None
        or user.school_id != scope.school_id_of(principal)
        or user.role != UserRole.TEACHER
        or user.status == UserStatus.DELETED
    ):
        raise not_found()
    return user


async def _teacher_outs(session: AsyncSession, users: list[User]) -> list[TeacherOut]:
    ids = [u.id for u in users]
    perms: dict[uuid.UUID, list[str]] = defaultdict(list)
    classes: dict[uuid.UUID, list[ClassRef]] = defaultdict(list)
    if ids:
        for teacher_id, permission in (
            await session.execute(
                select(TeacherPermissionGrant.teacher_id, TeacherPermissionGrant.permission).where(
                    TeacherPermissionGrant.teacher_id.in_(ids)
                )
            )
        ).all():
            perms[teacher_id].append(str(permission))
        for teacher_id, cls in (
            await session.execute(
                select(ClassTeacher.teacher_id, SchoolClass)
                .join(SchoolClass, SchoolClass.id == ClassTeacher.class_id)
                .where(ClassTeacher.teacher_id.in_(ids), SchoolClass.status == ClassStatus.ACTIVE)
                .order_by(SchoolClass.name)
            )
        ).all():
            classes[teacher_id].append(
                ClassRef(
                    id=cls.id,
                    name=cls.name,
                    language_code=cls.language_code,
                    cefr_level=cls.cefr_level,
                )
            )
    return [
        TeacherOut(
            id=u.id,
            email=u.email,
            first_name=u.first_name,
            last_name=u.last_name,
            status=u.status.value,
            permissions=sorted(perms[u.id]),
            classes=classes[u.id],
            last_login_at=u.last_login_at,
        )
        for u in users
    ]


async def list_teachers(
    session: AsyncSession,
    principal: Principal,
    *,
    limit: int,
    cursor: str | None,
    q: str | None,
    status: str | None,
) -> Page[TeacherOut]:
    stmt = (
        select(User)
        .where(
            User.school_id == scope.school_id_of(principal),
            User.role == UserRole.TEACHER,
            User.status != UserStatus.DELETED,
        )
        .order_by(User.id.desc())
        .limit(limit + 1)
    )
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(User.id < after)
    if status:
        stmt = stmt.where(User.status == UserStatus(status))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                User.first_name.ilike(pattern),
                User.last_name.ilike(pattern),
                User.email.ilike(pattern),
            )
        )
    users = list((await session.execute(stmt)).scalars().all())
    items = await _teacher_outs(session, users)
    return page_of(items, limit, users[limit - 1].id if len(users) > limit else None)


async def create_teacher(session: AsyncSession, principal: Principal, data: PersonIn) -> TeacherOut:
    school = await scope.school_of(session, principal)
    async with elevated(session, principal):  # e-mail uniqueness is global
        user = await create_invited_account(
            session,
            role=UserRole.TEACHER,
            school_id=school.id,
            school_name=school.name,
            email=str(data.email),
            first_name=data.first_name,
            last_name=data.last_name,
        )
        user.created_by = principal.user_id
    await scope.audit_school(
        session,
        principal,
        "school.teacher_created",
        target_type="user",
        target_id=user.id,
    )
    return (await _teacher_outs(session, [user]))[0]


async def update_teacher(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID, data: TeacherPatch
) -> TeacherOut:
    user = await _teacher_or_404(session, principal, user_id)
    if data.first_name:
        user.first_name = data.first_name
    if data.last_name:
        user.last_name = data.last_name
    if data.status == "suspended" and user.status != UserStatus.SUSPENDED:
        user.status = UserStatus.SUSPENDED
        async with elevated(session, principal):
            await revoke_all_sessions(session, user.id)
    elif data.status == "active" and user.status == UserStatus.SUSPENDED:
        user.status = UserStatus.ACTIVE if user.password_hash else UserStatus.PENDING_ACTIVATION
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.teacher_updated",
        target_type="user",
        target_id=user.id,
        metadata={"fields": sorted(data.model_fields_set), "status": data.status},
    )
    return (await _teacher_outs(session, [user]))[0]


async def reissue_teacher_password(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID
) -> None:
    user = await _teacher_or_404(session, principal, user_id)
    school = await scope.school_of(session, principal)
    async with elevated(session, principal):
        await reissue_temporary_password(session, user, school.name)
    await scope.audit_school(
        session,
        principal,
        "school.teacher_temp_password_reissued",
        target_type="user",
        target_id=user.id,
    )


async def set_permissions(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID, permissions: list[str]
) -> TeacherOut:
    user = await _teacher_or_404(session, principal, user_id)
    wanted = {TeacherPermission(p) for p in permissions}
    current = set(
        (
            await session.execute(
                select(TeacherPermissionGrant.permission).where(
                    TeacherPermissionGrant.teacher_id == user.id
                )
            )
        )
        .scalars()
        .all()
    )
    removed = current - wanted
    if removed:
        await session.execute(
            delete(TeacherPermissionGrant).where(
                TeacherPermissionGrant.teacher_id == user.id,
                TeacherPermissionGrant.permission.in_(removed),
            )
        )
    for permission in wanted - current:
        session.add(
            TeacherPermissionGrant(
                school_id=user.school_id,
                teacher_id=user.id,
                permission=permission,
                granted_by=principal.user_id,
            )
        )
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.teacher_permissions_changed",
        target_type="user",
        target_id=user.id,
        metadata={
            "granted": sorted(str(p) for p in wanted - current),
            "revoked": sorted(str(p) for p in removed),
        },
    )
    return (await _teacher_outs(session, [user]))[0]


# --- classes ----------------------------------------------------------------------------------


async def _class_outs(session: AsyncSession, classes: list[SchoolClass]) -> list[ClassOut]:
    ids = [c.id for c in classes]
    teachers: dict[uuid.UUID, list[TeacherRef]] = defaultdict(list)
    counts: dict[uuid.UUID, int] = {}
    groups: dict[uuid.UUID, list[GroupOut]] = defaultdict(list)
    if ids:
        for class_id, user in (
            await session.execute(
                select(ClassTeacher.class_id, User)
                .join(User, User.id == ClassTeacher.teacher_id)
                .where(ClassTeacher.class_id.in_(ids), User.status != UserStatus.DELETED)
                .order_by(User.last_name, User.first_name)
            )
        ).all():
            teachers[class_id].append(
                TeacherRef(id=user.id, first_name=user.first_name, last_name=user.last_name)
            )
        for class_id, count in (
            await session.execute(
                select(ClassEnrollment.class_id, func.count())
                .where(
                    ClassEnrollment.class_id.in_(ids),
                    ClassEnrollment.status == EnrollmentStatus.ACTIVE,
                )
                .group_by(ClassEnrollment.class_id)
            )
        ).all():
            counts[class_id] = count
        members = (
            select(func.count())
            .where(GroupMember.group_id == ClassGroup.id)
            .correlate(ClassGroup)
            .scalar_subquery()
        )
        for group, members_count in (
            await session.execute(
                select(ClassGroup, members)
                .where(ClassGroup.class_id.in_(ids))
                .order_by(ClassGroup.name)
            )
        ).all():
            groups[group.class_id].append(
                GroupOut(id=group.id, name=group.name, members_count=members_count)
            )
    return [
        ClassOut(
            id=c.id,
            name=c.name,
            language_code=c.language_code,
            cefr_level=c.cefr_level,
            description=c.description,
            academic_year=c.academic_year,
            status=c.status.value,
            teachers=teachers[c.id],
            students_count=counts.get(c.id, 0),
            groups=groups[c.id],
            created_by=c.created_by,
        )
        for c in classes
    ]


async def class_out(session: AsyncSession, cls: SchoolClass) -> ClassOut:
    return (await _class_outs(session, [cls]))[0]


async def list_classes(
    session: AsyncSession,
    principal: Principal,
    *,
    limit: int,
    cursor: str | None,
    language: str | None,
    level: str | None,
    status: str | None,
    q: str | None,
) -> Page[ClassOut]:
    stmt = (
        select(SchoolClass)
        .where(SchoolClass.school_id == scope.school_id_of(principal))
        .order_by(SchoolClass.id.desc())
        .limit(limit + 1)
    )
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(SchoolClass.id < after)
    if language:
        stmt = stmt.where(SchoolClass.language_code == language)
    if level:
        stmt = stmt.where(SchoolClass.cefr_level == level)
    if status:
        stmt = stmt.where(SchoolClass.status == ClassStatus(status))
    if q:
        stmt = stmt.where(SchoolClass.name.ilike(f"%{q.strip()}%"))
    classes = list((await session.execute(stmt)).scalars().all())
    items = await _class_outs(session, classes)
    return page_of(items, limit, classes[limit - 1].id if len(classes) > limit else None)


async def teacher_classes(session: AsyncSession, principal: Principal) -> list[ClassOut]:
    ids = await scope.teacher_class_ids(session, principal)
    if not ids:
        return []
    classes = list(
        (
            await session.execute(
                select(SchoolClass).where(SchoolClass.id.in_(ids)).order_by(SchoolClass.name)
            )
        )
        .scalars()
        .all()
    )
    return await _class_outs(session, classes)


async def _check_teachers(
    session: AsyncSession, principal: Principal, teacher_ids: list[uuid.UUID]
) -> set[uuid.UUID]:
    wanted = set(teacher_ids)
    if not wanted:
        return wanted
    found = set(
        (
            await session.execute(
                select(User.id).where(
                    User.id.in_(wanted),
                    User.school_id == scope.school_id_of(principal),
                    User.role == UserRole.TEACHER,
                    User.status != UserStatus.DELETED,
                )
            )
        )
        .scalars()
        .all()
    )
    if found != wanted:
        raise AppError(
            422,
            "validation_error",
            "Un des professeurs choisis n'appartient pas à l'établissement.",
            errors=[{"field": "teacher_ids", "code": "unknown_teacher", "message": ""}],
        )
    return wanted


async def _require_school_language(session: AsyncSession, school_id: uuid.UUID, code: str) -> None:
    if not await scope.school_language_active(session, school_id, code):
        raise AppError(
            422,
            "language_not_enabled",
            "Cette langue n'est pas activée pour l'établissement.",
            errors=[{"field": "language_code", "code": "language_not_enabled", "message": ""}],
        )


async def create_class(session: AsyncSession, principal: Principal, data: ClassCreate) -> ClassOut:
    school_id = scope.school_id_of(principal)
    await _require_school_language(session, school_id, data.language_code)
    teacher_ids = await _check_teachers(session, principal, data.teacher_ids)
    cls = SchoolClass(
        id=uuid7(),
        school_id=school_id,
        name=data.name,
        language_code=data.language_code,
        cefr_level=data.cefr_level,
        description=data.description,
        academic_year=data.academic_year,
        status=ClassStatus.ACTIVE,
        created_by=principal.user_id,
    )
    session.add(cls)
    await session.flush()
    for teacher_id in teacher_ids:
        session.add(
            ClassTeacher(
                school_id=school_id,
                class_id=cls.id,
                teacher_id=teacher_id,
                assigned_by=principal.user_id,
            )
        )
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.class_created",
        target_type="class",
        target_id=cls.id,
    )
    return await class_out(session, cls)


async def teacher_create_class(
    session: AsyncSession, principal: Principal, data: TeacherClassCreate
) -> ClassOut:
    """A teacher opens a class in a language of their school and teaches it (DEC-084). The
    school admin sees it like any other class and keeps renaming, archiving and assigning."""
    school_id = scope.school_id_of(principal)
    await _require_school_language(session, school_id, data.language_code)
    cls = SchoolClass(
        id=uuid7(),
        school_id=school_id,
        name=data.name,
        language_code=data.language_code,
        cefr_level=data.cefr_level,
        description=data.description,
        status=ClassStatus.ACTIVE,
        created_by=principal.user_id,
    )
    session.add(cls)
    await session.flush()
    session.add(
        ClassTeacher(
            school_id=school_id,
            class_id=cls.id,
            teacher_id=principal.user_id,
            assigned_by=principal.user_id,
        )
    )
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.class_created",
        target_type="class",
        target_id=cls.id,
        metadata={"by": "teacher"},
    )
    return await class_out(session, cls)


async def school_languages(session: AsyncSession, principal: Principal) -> list[str]:
    """Languages a class can be opened in: active for the school and on the platform."""
    rows = await session.execute(
        select(SchoolLanguage.language_code)
        .join(Language, Language.code == SchoolLanguage.language_code)
        .where(
            SchoolLanguage.school_id == scope.school_id_of(principal),
            SchoolLanguage.is_active.is_(True),
            Language.is_active.is_(True),
        )
        .order_by(SchoolLanguage.language_code)
    )
    return list(rows.scalars().all())


async def update_class(
    session: AsyncSession, principal: Principal, class_id: uuid.UUID, data: ClassPatch
) -> ClassOut:
    cls = await scope.class_in_scope(session, principal, class_id)
    for field in ("name", "cefr_level", "description", "academic_year"):
        if field in data.model_fields_set:
            value = getattr(data, field)
            if value is None and field in ("name", "cefr_level"):
                continue
            setattr(cls, field, value)
    if data.status is not None:
        cls.status = ClassStatus(data.status)
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.class_updated",
        target_type="class",
        target_id=cls.id,
        metadata={"fields": sorted(data.model_fields_set)},
    )
    return await class_out(session, cls)


async def set_class_teachers(
    session: AsyncSession, principal: Principal, class_id: uuid.UUID, teacher_ids: list[uuid.UUID]
) -> ClassOut:
    cls = await scope.class_in_scope(session, principal, class_id)
    wanted = await _check_teachers(session, principal, teacher_ids)
    current = set(
        (
            await session.execute(
                select(ClassTeacher.teacher_id).where(ClassTeacher.class_id == cls.id)
            )
        )
        .scalars()
        .all()
    )
    if current - wanted:
        await session.execute(
            delete(ClassTeacher).where(
                ClassTeacher.class_id == cls.id, ClassTeacher.teacher_id.in_(current - wanted)
            )
        )
    for teacher_id in wanted - current:
        session.add(
            ClassTeacher(
                school_id=cls.school_id,
                class_id=cls.id,
                teacher_id=teacher_id,
                assigned_by=principal.user_id,
            )
        )
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.class_teachers_changed",
        target_type="class",
        target_id=cls.id,
        metadata={
            "added": sorted(str(t) for t in wanted - current),
            "removed": sorted(str(t) for t in current - wanted),
        },
    )
    return await class_out(session, cls)


async def class_students(
    session: AsyncSession, principal: Principal, class_id: uuid.UUID
) -> list[StudentInClass]:
    cls = await scope.class_in_scope(session, principal, class_id)
    rows = (
        await session.execute(
            select(User, ClassEnrollment.enrolled_at)
            .join(ClassEnrollment, ClassEnrollment.user_id == User.id)
            .where(
                ClassEnrollment.class_id == cls.id,
                ClassEnrollment.status == EnrollmentStatus.ACTIVE,
            )
            .order_by(User.last_name, User.first_name)
        )
    ).all()
    groups: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for user_id, group_id in (
        await session.execute(
            select(GroupMember.user_id, GroupMember.group_id)
            .join(ClassGroup, ClassGroup.id == GroupMember.group_id)
            .where(ClassGroup.class_id == cls.id)
        )
    ).all():
        groups[user_id].append(group_id)
    return [
        StudentInClass(
            id=u.id,
            first_name=u.first_name,
            last_name=u.last_name,
            email=u.email,
            status=u.status.value,
            group_ids=groups[u.id],
            enrolled_at=enrolled_at,
        )
        for u, enrolled_at in rows
    ]


async def enroll_members(
    session: AsyncSession,
    principal: Principal,
    class_id: uuid.UUID,
    user_ids: list[uuid.UUID],
    group_id: uuid.UUID | None,
) -> list[StudentInClass]:
    """Enroll learners who are already active members of the school."""
    cls = await scope.class_in_scope(
        session, principal, class_id, permission=TeacherPermission.STUDENTS_CREATE
    )
    scope.require_active_class(cls)
    group = await scope.group_of_class(session, cls, group_id)
    wanted = set(user_ids)
    users = list(
        (
            await session.execute(
                select(User)
                .join(SchoolMembership, SchoolMembership.user_id == User.id)
                .where(
                    User.id.in_(wanted),
                    User.role == UserRole.STUDENT,
                    SchoolMembership.school_id == cls.school_id,
                    SchoolMembership.status == MembershipStatus.ACTIVE,
                )
            )
        )
        .scalars()
        .all()
    )
    if {u.id for u in users} != wanted:
        raise AppError(
            422,
            "not_member",
            "Un des élèves choisis n'est pas membre actif de l'établissement.",
        )
    via = (
        JoinedVia.TEACHER_CREATED if principal.role == UserRole.TEACHER else JoinedVia.ADMIN_CREATED
    )
    for user in users:
        await enroll(session, user=user, cls=cls, group=group, via=via, actor_id=principal.user_id)
    await scope.audit_school(
        session,
        principal,
        "school.class_students_enrolled",
        target_type="class",
        target_id=cls.id,
        metadata={"count": len(users)},
    )
    return await class_students(session, principal, cls.id)


async def remove_from_class(
    session: AsyncSession, principal: Principal, class_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    cls = await scope.class_in_scope(session, principal, class_id)
    if not await leave_class(session, cls, user_id):
        raise not_found()
    await scope.audit_school(
        session,
        principal,
        "school.class_student_removed",
        target_type="user",
        target_id=user_id,
        metadata={"class_id": str(cls.id)},
    )


# --- groups -----------------------------------------------------------------------------------


async def _group_or_404(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID
) -> tuple[ClassGroup, SchoolClass]:
    group = await session.get(ClassGroup, group_id)
    if group is None or group.school_id != scope.school_id_of(principal):
        raise not_found()
    cls = await scope.class_in_scope(session, principal, group.class_id)
    return group, cls


def _group_name_taken() -> AppError:
    return AppError(409, "conflict", "Un groupe porte déjà ce nom dans cette classe.")


async def create_group(
    session: AsyncSession, principal: Principal, class_id: uuid.UUID, name: str
) -> ClassOut:
    cls = await scope.class_in_scope(session, principal, class_id)
    try:
        async with session.begin_nested():
            session.add(ClassGroup(id=uuid7(), school_id=cls.school_id, class_id=cls.id, name=name))
    except IntegrityError as exc:
        raise _group_name_taken() from exc
    return await class_out(session, cls)


async def rename_group(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, name: str
) -> ClassOut:
    group, cls = await _group_or_404(session, principal, group_id)
    try:
        async with session.begin_nested():
            group.name = name
    except IntegrityError as exc:
        raise _group_name_taken() from exc
    return await class_out(session, cls)


async def delete_group(session: AsyncSession, principal: Principal, group_id: uuid.UUID) -> None:
    group, _ = await _group_or_404(session, principal, group_id)
    await session.delete(group)
    await session.flush()


async def set_group_members(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, user_ids: list[uuid.UUID]
) -> ClassOut:
    group, cls = await _group_or_404(session, principal, group_id)
    wanted = set(user_ids)
    enrolled = set(
        (
            await session.execute(
                select(ClassEnrollment.user_id).where(
                    ClassEnrollment.class_id == cls.id,
                    ClassEnrollment.user_id.in_(wanted),
                    ClassEnrollment.status == EnrollmentStatus.ACTIVE,
                )
            )
        )
        .scalars()
        .all()
    )
    if enrolled != wanted:
        raise AppError(422, "not_enrolled", "Un des élèves choisis n'est pas inscrit à la classe.")
    await session.execute(delete(GroupMember).where(GroupMember.group_id == group.id))
    for user_id in wanted:
        session.add(GroupMember(school_id=cls.school_id, group_id=group.id, user_id=user_id))
    await session.flush()
    return await class_out(session, cls)
