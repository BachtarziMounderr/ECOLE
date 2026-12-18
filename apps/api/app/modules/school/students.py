"""School students (§23, §29, DEC-006/008/034)."""

import uuid
from collections import defaultdict
from datetime import datetime

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql.expression import Exists
from sqlalchemy.sql.selectable import ScalarSelect

from app.core.audit import audit
from app.core.authz import Principal, elevated
from app.core.errors import AppError, forbidden, not_found
from app.core.pagination import Page, decode_cursor, page_of
from app.modules.identity.accounts import reissue_temporary_password
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.identity.service import create_and_send_password_reset
from app.modules.learning.models import LearnerLanguage
from app.modules.organization.models import (
    ClassEnrollment,
    EnrollmentStatus,
    JoinedVia,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
    TeacherPermission,
)
from app.modules.school import scope
from app.modules.school.enrollment import (
    LinkOutcome,
    NewStudent,
    create_or_link_student,
    email_unavailable,
    find_user_by_email,
    leave_school,
)
from app.modules.school.schemas import (
    ClassRef,
    StudentCreate,
    StudentCreated,
    StudentOut,
    StudentPatch,
)


async def classes_by_user(
    session: AsyncSession, school_id: uuid.UUID, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[ClassRef]]:
    """Active classes of THIS school only (never another school's, DEC-006)."""
    out: dict[uuid.UUID, list[ClassRef]] = defaultdict(list)
    if not user_ids:
        return out
    rows = await session.execute(
        select(ClassEnrollment.user_id, SchoolClass)
        .join(SchoolClass, SchoolClass.id == ClassEnrollment.class_id)
        .where(
            ClassEnrollment.school_id == school_id,
            ClassEnrollment.user_id.in_(user_ids),
            ClassEnrollment.status == EnrollmentStatus.ACTIVE,
        )
        .order_by(SchoolClass.name)
    )
    for user_id, cls in rows.all():
        out[user_id].append(
            ClassRef(
                id=cls.id, name=cls.name, language_code=cls.language_code, cefr_level=cls.cefr_level
            )
        )
    return out


def _last_activity(school_id: uuid.UUID) -> ScalarSelect[datetime | None]:
    """Last activity in the languages of this school's active classes only: a school never
    learns about the learner's other schools or autonomous languages (DEC-006)."""
    school_languages = (
        select(SchoolClass.language_code)
        .join(ClassEnrollment, ClassEnrollment.class_id == SchoolClass.id)
        .where(
            ClassEnrollment.user_id == User.id,
            ClassEnrollment.status == EnrollmentStatus.ACTIVE,
            SchoolClass.school_id == school_id,
        )
    )
    return (
        select(func.max(LearnerLanguage.last_activity_at))
        .where(
            LearnerLanguage.user_id == User.id,
            LearnerLanguage.language_code.in_(school_languages),
        )
        .correlate(User)
        .scalar_subquery()
    )


def _out(
    user: User,
    membership: SchoolMembership,
    classes: list[ClassRef],
    last_activity_at: datetime | None,
) -> StudentOut:
    return StudentOut(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        status=user.status.value,
        membership_status=membership.status.value,
        student_number=membership.student_number,
        classes=classes,
        joined_at=membership.joined_at,
        last_activity_at=last_activity_at,
    )


def _in_teacher_classes(
    user_id_col: InstrumentedAttribute[uuid.UUID] | uuid.UUID, class_ids: set[uuid.UUID]
) -> Exists:
    return exists().where(
        ClassEnrollment.user_id == user_id_col,
        ClassEnrollment.class_id.in_(class_ids),
        ClassEnrollment.status == EnrollmentStatus.ACTIVE,
    )


async def list_students(
    session: AsyncSession,
    principal: Principal,
    *,
    limit: int,
    cursor: str | None,
    q: str | None,
    class_id: uuid.UUID | None,
    status: str | None,
) -> Page[StudentOut]:
    school_id = scope.school_id_of(principal)
    stmt = (
        select(User, SchoolMembership, _last_activity(school_id))
        .join(SchoolMembership, SchoolMembership.user_id == User.id)
        .where(SchoolMembership.school_id == school_id, User.role == UserRole.STUDENT)
        .order_by(SchoolMembership.id.desc())
        .limit(limit + 1)
    )
    if principal.role == UserRole.TEACHER:
        # « Élèves de ses classes » = active enrollment in one of their active classes.
        mine = await scope.teacher_class_ids(session, principal)
        stmt = stmt.where(
            SchoolMembership.status == MembershipStatus.ACTIVE,
            _in_teacher_classes(User.id, mine),
        )
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(SchoolMembership.id < after)
    if status:
        stmt = stmt.where(SchoolMembership.status == MembershipStatus(status))
    if class_id is not None:
        stmt = stmt.where(_in_teacher_classes(User.id, {class_id}))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                User.first_name.ilike(pattern),
                User.last_name.ilike(pattern),
                User.email.ilike(pattern),
                SchoolMembership.student_number.ilike(pattern),
            )
        )
    rows = (await session.execute(stmt)).all()
    classes = await classes_by_user(session, school_id, [u.id for u, _, _ in rows])
    items = [_out(u, m, classes.get(u.id, []), last) for u, m, last in rows]
    cursor_id = rows[limit - 1][1].id if len(rows) > limit else None
    return page_of(items, limit, cursor_id)


async def _student_in_scope(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID
) -> tuple[User, SchoolMembership]:
    school_id = scope.school_id_of(principal)
    row = (
        await session.execute(
            select(User, SchoolMembership)
            .join(SchoolMembership, SchoolMembership.user_id == User.id)
            .where(
                User.id == user_id,
                User.role == UserRole.STUDENT,
                SchoolMembership.school_id == school_id,
            )
        )
    ).first()
    if row is None:
        raise not_found()
    user, membership = row
    if principal.role == UserRole.TEACHER:
        mine = await scope.teacher_class_ids(session, principal)
        visible = membership.status == MembershipStatus.ACTIVE and await session.scalar(
            select(_in_teacher_classes(user.id, mine))
        )
        if not visible:
            raise not_found()
    return user, membership


async def get_student(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID
) -> StudentOut:
    user, membership = await _student_in_scope(session, principal, user_id)
    classes = await classes_by_user(session, membership.school_id, [user.id])
    last = await session.scalar(
        select(_last_activity(membership.school_id)).select_from(User).where(User.id == user.id)
    )
    return _out(user, membership, classes.get(user.id, []), last)


async def create_student(
    session: AsyncSession, principal: Principal, data: StudentCreate
) -> StudentCreated:
    cls = await scope.class_in_scope(
        session, principal, data.class_id, permission=TeacherPermission.STUDENTS_CREATE
    )
    scope.require_active_class(cls)
    group = await scope.group_of_class(session, cls, data.group_id)
    if data.language_code is not None and data.language_code != cls.language_code:
        raise AppError(422, "validation_error", "La langue ne correspond pas à celle de la classe.")
    school = await scope.school_of(session, principal)
    via = (
        JoinedVia.TEACHER_CREATED if principal.role == UserRole.TEACHER else JoinedVia.ADMIN_CREATED
    )
    async with elevated(session, principal):
        outcome, user = await create_or_link_student(
            session,
            school=school,
            cls=cls,
            group=group,
            data=NewStudent(
                email=str(data.email),
                first_name=data.first_name,
                last_name=data.last_name,
                start_level=data.start_level,
                student_number=data.student_number,
                guardian_consent_attested=data.guardian_consent_attested,
            ),
            via=via,
            actor_id=principal.user_id,
            by_admin=principal.role == UserRole.SCHOOL_ADMIN,
        )
    if outcome == LinkOutcome.ALREADY_ENROLLED:
        raise AppError(409, "already_enrolled", "Cet élève est déjà inscrit dans cette classe.")
    await audit(
        session,
        f"school.student_{outcome}",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=school.id,
        target_type="user",
        target_id=user.id,
        metadata={"class_id": str(cls.id)},
    )
    return StudentCreated(
        student=await get_student(session, principal, user.id),
        account="created" if outcome == LinkOutcome.CREATED else "linked",
    )


async def _managed_by_school(session: AsyncSession, principal: Principal, user: User) -> bool:
    """True when this school created the account (staff of this school) and the learner belongs
    to no other school: only then may the school edit its identity or reissue its credentials."""
    async with elevated(session, principal):
        if user.created_by is None:
            return False
        creator = await session.get(User, user.created_by)
        if creator is None or creator.school_id != principal.school_id:
            return False
        others = await session.scalar(
            select(func.count())
            .select_from(SchoolMembership)
            .where(
                SchoolMembership.user_id == user.id,
                SchoolMembership.school_id != principal.school_id,
            )
        )
    return not others


async def update_student(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID, data: StudentPatch
) -> StudentOut:
    user, membership = await _student_in_scope(session, principal, user_id)
    identity = data.model_dump(exclude_unset=True, include={"first_name", "last_name", "email"})
    if identity:
        # DEC-006: once activated, the learner owns their profile; before that, only the school
        # that created the account (and no other) may correct it.
        if user.status != UserStatus.PENDING_ACTIVATION or not await _managed_by_school(
            session, principal, user
        ):
            raise forbidden(
                "profile_owned_by_student",
                "Seul l'élève peut modifier l'identité de ce compte.",
            )
        if membership.status != MembershipStatus.ACTIVE:
            raise AppError(409, "conflict", "Cet élève a quitté l'établissement.")
        school = await scope.school_of(session, principal)
        async with elevated(session, principal):
            new_email = identity.get("email")
            email_changed = new_email is not None and str(new_email).lower() != user.email.lower()
            if email_changed:
                other = await find_user_by_email(session, str(new_email))
                if other is not None:
                    raise email_unavailable()
                user.email = str(new_email)
            if identity.get("first_name"):
                user.first_name = identity["first_name"]
            if identity.get("last_name"):
                user.last_name = identity["last_name"]
            await session.flush()
            if email_changed:
                # The temporary password went to the old address: send a new one.
                await reissue_temporary_password(session, user, school.name)
    if "student_number" in data.model_fields_set:
        membership.student_number = data.student_number
    await audit(
        session,
        "school.student_updated",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=membership.school_id,
        target_type="user",
        target_id=user.id,
        metadata={"fields": sorted(data.model_fields_set)},
    )
    await session.flush()
    return await get_student(session, principal, user.id)


async def resend_welcome(session: AsyncSession, principal: Principal, user_id: uuid.UUID) -> None:
    if principal.role == UserRole.TEACHER:
        scope.require(principal, TeacherPermission.STUDENTS_CREATE)
    user, membership = await _student_in_scope(session, principal, user_id)
    if user.status == UserStatus.PENDING_ACTIVATION and not await _managed_by_school(
        session, principal, user
    ):
        # The account was not created by this school: its welcome e-mail is not ours to resend.
        raise forbidden(
            "profile_owned_by_student",
            "Ce compte n'a pas été créé par votre établissement : l'élève peut utiliser "
            "« Mot de passe oublié ».",
        )
    if user.status != UserStatus.PENDING_ACTIVATION:
        raise AppError(
            409,
            "already_active",
            "Ce compte est déjà activé : l'élève peut utiliser « Mot de passe oublié ».",
        )
    school = await scope.school_of(session, principal)
    async with elevated(session, principal):
        await reissue_temporary_password(session, user, school.name)
    await audit(
        session,
        "school.student_welcome_resent",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=membership.school_id,
        target_type="user",
        target_id=user.id,
    )


async def send_password_reset(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID
) -> None:
    user, membership = await _student_in_scope(session, principal, user_id)
    if user.status != UserStatus.ACTIVE or membership.status != MembershipStatus.ACTIVE:
        raise AppError(
            409,
            "conflict",
            "Réinitialisation impossible : utilisez « Renvoyer l'e-mail de bienvenue » pour un "
            "compte non activé.",
        )
    async with elevated(session, principal):
        await create_and_send_password_reset(session, user)
    await audit(
        session,
        "school.student_password_reset_sent",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=membership.school_id,
        target_type="user",
        target_id=user.id,
    )


async def set_suspended(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID, *, suspended: bool
) -> StudentOut:
    """Admin only. A suspended learner keeps their account and enrollments but loses access to
    the school (memberships are re-read on every request); reactivation restores it."""
    user, membership = await _student_in_scope(session, principal, user_id)
    if membership.status == MembershipStatus.LEFT:
        raise AppError(409, "conflict", "Cet élève a quitté l'établissement.")
    target = MembershipStatus.SUSPENDED if suspended else MembershipStatus.ACTIVE
    if membership.status != target:
        membership.status = target
        await session.flush()
        await audit(
            session,
            "school.student_suspended" if suspended else "school.student_reactivated",
            actor_id=principal.user_id,
            actor_role=principal.role.value,
            school_id=membership.school_id,
            target_type="user",
            target_id=user.id,
        )
    return await get_student(session, principal, user.id)


async def leave(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID, reason: str | None
) -> None:
    user, membership = await _student_in_scope(session, principal, user_id)
    if membership.status == MembershipStatus.LEFT:
        return
    await leave_school(session, membership.school_id, user.id)
    await audit(
        session,
        "school.student_left",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=membership.school_id,
        target_type="user",
        target_id=user.id,
        metadata={"reason": reason} if reason else None,
    )
