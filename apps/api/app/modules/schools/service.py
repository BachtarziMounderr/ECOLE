"""Partner schools and their administrators, managed by the super-admin (§29, §35, §41)."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import ScalarSelect

from app.core.audit import audit
from app.core.authz import Principal
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.pagination import Page, decode_cursor, page_of
from app.modules.identity.accounts import create_invited_account, reissue_temporary_password
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.identity.service import revoke_all_sessions
from app.modules.organization.models import (
    ClassStatus,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
)
from app.modules.platform.models import Language
from app.modules.schools.models import School, SchoolLanguage, SchoolStatus
from app.modules.schools.schemas import (
    AdminCreate,
    SchoolCreate,
    SchoolDetail,
    SchoolPatch,
    SchoolSummary,
    UserSummary,
)


def _students_count() -> ScalarSelect[int]:
    return (
        select(func.count())
        .where(
            SchoolMembership.school_id == School.id,
            SchoolMembership.status == MembershipStatus.ACTIVE,
        )
        .correlate(School)
        .scalar_subquery()
    )


def _staff_count(role: UserRole) -> ScalarSelect[int]:
    return (
        select(func.count())
        .where(User.school_id == School.id, User.role == role, User.status != UserStatus.DELETED)
        .correlate(School)
        .scalar_subquery()
    )


async def list_schools(
    session: AsyncSession, *, limit: int, cursor: str | None, status: str | None, q: str | None
) -> Page[SchoolSummary]:
    stmt = (
        select(School, _students_count(), _staff_count(UserRole.TEACHER))
        .order_by(School.id.desc())
        .limit(limit + 1)
    )
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(School.id < after)
    if status:
        stmt = stmt.where(School.status == SchoolStatus(status))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(School.name.ilike(pattern), School.slug.ilike(pattern)))
    rows = (await session.execute(stmt)).all()
    items = [
        SchoolSummary(
            id=s.id,
            name=s.name,
            slug=s.slug,
            status=s.status.value,
            students_count=students,
            teachers_count=teachers,
            created_at=s.created_at,
        )
        for s, students, teachers in rows
    ]
    return page_of(items, limit, items[limit - 1].id if len(items) > limit else None)


async def _school_or_404(session: AsyncSession, school_id: uuid.UUID) -> School:
    school = await session.get(School, school_id)
    if school is None:
        raise not_found()
    return school


async def school_detail(session: AsyncSession, school_id: uuid.UUID) -> SchoolDetail:
    school = await _school_or_404(session, school_id)
    students, teachers, admins = (
        await session.execute(
            select(
                _students_count(),
                _staff_count(UserRole.TEACHER),
                _staff_count(UserRole.SCHOOL_ADMIN),
            ).where(School.id == school_id)
        )
    ).one()
    classes = await session.scalar(
        select(func.count()).where(
            SchoolClass.school_id == school_id, SchoolClass.status == ClassStatus.ACTIVE
        )
    )
    languages = (
        await session.execute(
            select(SchoolLanguage.language_code)
            .where(SchoolLanguage.school_id == school_id, SchoolLanguage.is_active.is_(True))
            .order_by(SchoolLanguage.language_code)
        )
    ).scalars()
    return SchoolDetail(
        id=school.id,
        name=school.name,
        slug=school.slug,
        status=school.status.value,
        students_count=students,
        teachers_count=teachers,
        admins_count=admins,
        classes_count=classes or 0,
        created_at=school.created_at,
        contact_email=school.contact_email,
        timezone=school.timezone,
        languages=list(languages),
    )


async def create_school(session: AsyncSession, actor: Principal, data: SchoolCreate) -> School:
    if await session.scalar(select(School.id).where(School.slug == data.slug)):
        raise AppError(
            409,
            "already_exists",
            "Cet identifiant d'école est déjà utilisé.",
            errors=[{"field": "slug", "code": "already_exists", "message": ""}],
        )
    codes = sorted(set(data.languages))
    active = set(
        (
            await session.execute(
                select(Language.code).where(Language.code.in_(codes), Language.is_active.is_(True))
            )
        ).scalars()
    )
    if missing := [c for c in codes if c not in active]:
        raise AppError(
            422,
            "validation_error",
            "Langue inconnue ou inactive sur la plateforme : " + ", ".join(missing),
            errors=[{"field": "languages", "code": "language_inactive", "message": ""}],
        )
    school = School(
        id=uuid7(),
        name=data.name,
        slug=data.slug,
        contact_email=str(data.contact_email) if data.contact_email else None,
        timezone=data.timezone,
        created_by=actor.user_id,
    )
    session.add(school)
    await session.flush()
    session.add_all(SchoolLanguage(school_id=school.id, language_code=c) for c in codes)
    await audit(
        session,
        "school.created",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        school_id=school.id,
        target_type="school",
        target_id=school.id,
        metadata={"slug": school.slug, "languages": codes},
    )
    return school


async def update_school(
    session: AsyncSession, actor: Principal, school_id: uuid.UUID, data: SchoolPatch
) -> School:
    school = await _school_or_404(session, school_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes and data.name:
        school.name = data.name
    if "contact_email" in changes:
        school.contact_email = str(data.contact_email) if data.contact_email else None
    if data.status and data.status != school.status.value:
        previous = school.status
        school.status = SchoolStatus(data.status)
        if school.status != SchoolStatus.ACTIVE:
            # Staff sessions end now (DEC-054); students keep their account and other schools.
            staff = (
                await session.execute(select(User.id).where(User.school_id == school.id))
            ).scalars()
            for user_id in staff:
                await revoke_all_sessions(session, user_id)
        await audit(
            session,
            f"school.{school.status.value}",
            actor_id=actor.user_id,
            actor_role=actor.role.value,
            school_id=school.id,
            target_type="school",
            target_id=school.id,
            metadata={"from": previous.value},
        )
    if {"name", "contact_email"} & changes.keys():
        await audit(
            session,
            "school.updated",
            actor_id=actor.user_id,
            actor_role=actor.role.value,
            school_id=school.id,
            target_type="school",
            target_id=school.id,
            metadata={"fields": sorted({"name", "contact_email"} & changes.keys())},
        )
    return school


# --- administrators ---------------------------------------------------------------------------


def _summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        status=user.status.value,
        mfa_enabled=user.mfa_enabled_at is not None,
        last_login_at=user.last_login_at,
    )


async def list_admins(session: AsyncSession, school_id: uuid.UUID) -> list[UserSummary]:
    await _school_or_404(session, school_id)
    users = (
        await session.execute(
            select(User)
            .where(
                User.school_id == school_id,
                User.role == UserRole.SCHOOL_ADMIN,
                User.status != UserStatus.DELETED,
            )
            .order_by(User.last_name, User.first_name)
        )
    ).scalars()
    return [_summary(u) for u in users]


async def create_admin(
    session: AsyncSession, actor: Principal, school_id: uuid.UUID, data: AdminCreate
) -> UserSummary:
    school = await _school_or_404(session, school_id)
    if school.status != SchoolStatus.ACTIVE:
        raise AppError(409, "conflict", "Réactivez l'école avant d'y ajouter un administrateur.")
    user = await create_invited_account(
        session,
        role=UserRole.SCHOOL_ADMIN,
        school_id=school.id,
        school_name=school.name,
        email=str(data.email),
        first_name=data.first_name,
        last_name=data.last_name,
    )
    await audit(
        session,
        "school.admin_created",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        school_id=school.id,
        target_type="user",
        target_id=user.id,
    )
    return _summary(user)


async def _admin_or_404(session: AsyncSession, school_id: uuid.UUID, user_id: uuid.UUID) -> User:
    user = await session.get(User, user_id)
    if (
        user is None
        or user.school_id != school_id
        or user.role != UserRole.SCHOOL_ADMIN
        or user.status == UserStatus.DELETED
    ):
        raise not_found()
    return user


async def set_admin_status(
    session: AsyncSession, actor: Principal, school_id: uuid.UUID, user_id: uuid.UUID, status: str
) -> UserSummary:
    user = await _admin_or_404(session, school_id, user_id)
    if status == "suspended":
        user.status = UserStatus.SUSPENDED
        await revoke_all_sessions(session, user.id)
    elif user.status == UserStatus.SUSPENDED:
        # Back to where they were: activated accounts have a personal password.
        user.status = UserStatus.ACTIVE if user.password_hash else UserStatus.PENDING_ACTIVATION
    await audit(
        session,
        f"school.admin_{status}",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        school_id=school_id,
        target_type="user",
        target_id=user.id,
    )
    return _summary(user)


async def reissue_admin_password(
    session: AsyncSession, actor: Principal, school_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    user = await _admin_or_404(session, school_id, user_id)
    school = await _school_or_404(session, school_id)
    await reissue_temporary_password(session, user, school.name)
    await audit(
        session,
        "school.admin_temp_password_reissued",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        school_id=school_id,
        target_type="user",
        target_id=user.id,
    )
