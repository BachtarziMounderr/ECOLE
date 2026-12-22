"""Scope checks of the school space (RBAC_MATRIX §3, §5).

Order: tenant (school_id from the principal, never from the request) → assignment (a
teacher only reaches the active classes of `class_teachers`) → delegated permission.
Out of scope = 404; a teacher missing a permission on a class they do see = 403."""

import uuid
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.authz import Principal
from app.core.errors import AppError, forbidden, not_found
from app.modules.identity.models import UserRole
from app.modules.organization.models import (
    ClassGroup,
    ClassStatus,
    ClassTeacher,
    SchoolClass,
    TeacherPermission,
)
from app.modules.platform.models import Language
from app.modules.schools.models import School, SchoolLanguage


def school_id_of(principal: Principal) -> uuid.UUID:
    if principal.school_id is None:  # require_roles guarantees staff; defensive
        raise not_found()
    return principal.school_id


async def school_of(session: AsyncSession, principal: Principal) -> School:
    school = await session.get(School, school_id_of(principal))
    if school is None:
        raise not_found()
    return school


def require(principal: Principal, permission: TeacherPermission) -> None:
    """School admins hold every delegable permission; teachers need the grant."""
    if not principal.has_permission(permission):
        raise forbidden()


async def teacher_class_ids(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    """« Ses classes » = assigned AND active (RBAC_MATRIX §5)."""
    rows = await session.execute(
        select(ClassTeacher.class_id)
        .join(SchoolClass, SchoolClass.id == ClassTeacher.class_id)
        .where(
            ClassTeacher.teacher_id == principal.user_id,
            SchoolClass.status == ClassStatus.ACTIVE,
        )
    )
    return set(rows.scalars().all())


async def class_in_scope(
    session: AsyncSession,
    principal: Principal,
    class_id: uuid.UUID,
    *,
    permission: TeacherPermission | None = None,
) -> SchoolClass:
    cls = await session.get(SchoolClass, class_id)
    if cls is None or cls.school_id != school_id_of(principal):
        raise not_found()
    if principal.role == UserRole.TEACHER:
        assigned = await session.scalar(
            select(
                exists().where(
                    ClassTeacher.class_id == cls.id,
                    ClassTeacher.teacher_id == principal.user_id,
                )
            )
        )
        if not assigned or cls.status != ClassStatus.ACTIVE:
            raise not_found()
    elif principal.role != UserRole.SCHOOL_ADMIN:
        raise not_found()
    if permission is not None:
        require(principal, permission)
    return cls


async def invite_class_in_scope(
    session: AsyncSession, principal: Principal, class_id: uuid.UUID
) -> SchoolClass:
    """Invitation codes of a class (DEC-005, DEC-084): the school admin; a teacher of the
    class who holds `students.invite`; or the teacher who created the class themself."""
    cls = await class_in_scope(session, principal, class_id)
    if principal.role == UserRole.TEACHER and cls.created_by != principal.user_id:
        require(principal, TeacherPermission.STUDENTS_INVITE)
    return cls


async def teacher_invite_class_ids(session: AsyncSession, principal: Principal) -> set[uuid.UUID]:
    """Classes whose codes a teacher manages: all of theirs with the permission, otherwise
    those they created."""
    ids = await teacher_class_ids(session, principal)
    if principal.has_permission(TeacherPermission.STUDENTS_INVITE) or not ids:
        return ids
    rows = await session.execute(
        select(SchoolClass.id).where(
            SchoolClass.id.in_(ids), SchoolClass.created_by == principal.user_id
        )
    )
    return set(rows.scalars().all())


async def group_of_class(
    session: AsyncSession, cls: SchoolClass, group_id: uuid.UUID | None
) -> ClassGroup | None:
    if group_id is None:
        return None
    group = await session.get(ClassGroup, group_id)
    if group is None or group.class_id != cls.id or group.school_id != cls.school_id:
        raise not_found("Groupe introuvable dans cette classe.")
    return group


def require_active_class(cls: SchoolClass) -> None:
    if cls.status != ClassStatus.ACTIVE:
        raise AppError(409, "class_archived", "Cette classe est archivée.")


async def school_language_active(session: AsyncSession, school_id: uuid.UUID, code: str) -> bool:
    found = await session.scalar(
        select(
            exists()
            .where(
                SchoolLanguage.school_id == school_id,
                SchoolLanguage.language_code == code,
                SchoolLanguage.is_active.is_(True),
            )
            .where(Language.code == SchoolLanguage.language_code, Language.is_active.is_(True))
        )
    )
    return bool(found)


async def audit_school(
    session: AsyncSession,
    principal: Principal,
    action: str,
    *,
    target_type: str,
    target_id: uuid.UUID,
    metadata: dict[str, Any] | None = None,
) -> None:
    await audit(
        session,
        action,
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=principal.school_id,
        target_type=target_type,
        target_id=target_id,
        metadata=metadata,
    )
