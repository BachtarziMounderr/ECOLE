"""The school itself: profile, languages, dashboard (§29, §40); a learner's memberships."""

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.identity.service import collation_key
from app.modules.organization.models import (
    ClassEnrollment,
    ClassStatus,
    ClassTeacher,
    EnrollmentStatus,
    InvitationCode,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
)
from app.modules.platform.models import Language
from app.modules.school import scope
from app.modules.school.models import CsvImport, ImportStatus
from app.modules.school.schemas import (
    MembershipClassOut,
    MembershipOut,
    SchoolDashboardOut,
    SchoolLanguageOut,
    SchoolOut,
    SchoolSettingsIn,
)
from app.modules.schools.appearance import SETTINGS_KEY as APPEARANCE_KEY
from app.modules.schools.appearance import Appearance, appearance_of
from app.modules.schools.models import School, SchoolLanguage


async def _languages(session: AsyncSession, school_id: uuid.UUID) -> list[SchoolLanguageOut]:
    """Every platform-active language, flagged with whether this school offers it."""
    offered = {
        code: active
        for code, active in (
            await session.execute(
                select(SchoolLanguage.language_code, SchoolLanguage.is_active).where(
                    SchoolLanguage.school_id == school_id
                )
            )
        ).all()
    }
    languages = (
        await session.execute(
            select(Language).where(Language.is_active.is_(True)).order_by(Language.code)
        )
    ).scalars()
    return [
        SchoolLanguageOut(code=x.code, name_fr=x.name_fr, is_active=offered.get(x.code, False))
        for x in languages
    ]


async def get_school(session: AsyncSession, principal: Principal) -> SchoolOut:
    school = await scope.school_of(session, principal)
    return SchoolOut(
        id=school.id,
        name=school.name,
        contact_email=school.contact_email,
        timezone=school.timezone,
        languages=await _languages(session, school.id),
        appearance=appearance_of(school.settings),
    )


async def update_settings(
    session: AsyncSession, principal: Principal, data: SchoolSettingsIn
) -> SchoolOut:
    school = await scope.school_of(session, principal)
    changes: dict[str, Any] = {}
    if data.name is not None and data.name != school.name:
        changes["name"] = {"old": school.name, "new": data.name}
        school.name = data.name
    if data.timezone is not None and data.timezone != school.timezone:
        # PostgreSQL's IANA list: no extra dependency, same database as the stored value.
        known = await session.scalar(
            text("SELECT 1 FROM pg_timezone_names WHERE name = :tz"), {"tz": data.timezone}
        )
        if not known:
            raise AppError(422, "validation_error", "Fuseau horaire inconnu.")
        changes["timezone"] = {"old": school.timezone, "new": data.timezone}
        school.timezone = data.timezone
    if "contact_email" in data.model_fields_set:
        contact = str(data.contact_email) if data.contact_email else None
        if contact != school.contact_email:
            changes["contact_email"] = {"old": school.contact_email, "new": contact}
            school.contact_email = contact
    if data.appearance is not None:
        old = appearance_of(school.settings)
        new = Appearance(accent=data.appearance.accent, photo=data.appearance.photo)
        if new != old:
            changes["appearance"] = {"old": old.model_dump(), "new": new.model_dump()}
            # A new dict: the platform's keys (AI budget) stay, and SQLAlchemy sees the change.
            school.settings = {**(school.settings or {}), APPEARANCE_KEY: new.model_dump()}
    await session.flush()
    if changes:
        await scope.audit_school(
            session,
            principal,
            "school.settings_updated",
            target_type="school",
            target_id=school.id,
            metadata=changes,
        )
    return await get_school(session, principal)


async def set_languages(session: AsyncSession, principal: Principal, codes: list[str]) -> SchoolOut:
    school = await scope.school_of(session, principal)
    wanted = set(codes)
    platform = set(
        (
            await session.execute(
                select(Language.code).where(Language.code.in_(wanted), Language.is_active.is_(True))
            )
        )
        .scalars()
        .all()
    )
    if platform != wanted:
        raise AppError(
            422, "language_not_enabled", "Une des langues n'est pas proposée par la plateforme."
        )
    in_use = set(
        (
            await session.execute(
                select(SchoolClass.language_code).where(
                    SchoolClass.school_id == school.id,
                    SchoolClass.status == ClassStatus.ACTIVE,
                    SchoolClass.language_code.not_in(wanted),
                )
            )
        )
        .scalars()
        .all()
    )
    if in_use:
        raise AppError(
            409,
            "language_in_use",
            "Des classes actives utilisent encore cette langue : archivez-les d'abord.",
        )
    rows = {
        row.language_code: row
        for row in (
            await session.execute(
                select(SchoolLanguage).where(SchoolLanguage.school_id == school.id)
            )
        ).scalars()
    }
    for code, row in rows.items():
        row.is_active = code in wanted
    for code in wanted - rows.keys():
        session.add(SchoolLanguage(school_id=school.id, language_code=code, is_active=True))
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.languages_changed",
        target_type="school",
        target_id=school.id,
        metadata={"languages": sorted(wanted)},
    )
    return await get_school(session, principal)


async def dashboard(session: AsyncSession, principal: Principal) -> SchoolDashboardOut:
    school_id = scope.school_id_of(principal)
    now = utcnow()
    active_members = (
        select(SchoolMembership.user_id)
        .where(
            SchoolMembership.school_id == school_id,
            SchoolMembership.status == MembershipStatus.ACTIVE,
        )
        .scalar_subquery()
    )
    students_active = await session.scalar(
        select(func.count()).where(User.id.in_(active_members), User.role == UserRole.STUDENT)
    )
    pending = await session.scalar(
        select(func.count()).where(
            User.id.in_(active_members), User.status == UserStatus.PENDING_ACTIVATION
        )
    )
    total = await session.scalar(
        select(func.count()).where(SchoolMembership.school_id == school_id)
    )
    teachers = await session.scalar(
        select(func.count()).where(
            User.school_id == school_id,
            User.role == UserRole.TEACHER,
            User.status != UserStatus.DELETED,
        )
    )
    classes = await session.scalar(
        select(func.count()).where(
            SchoolClass.school_id == school_id, SchoolClass.status == ClassStatus.ACTIVE
        )
    )
    codes = await session.scalar(
        select(func.count()).where(
            InvitationCode.school_id == school_id,
            InvitationCode.is_active.is_(True),
            InvitationCode.expires_at > now,
            InvitationCode.use_count < InvitationCode.max_uses,
        )
    )
    imports = await session.scalar(
        select(func.count()).where(
            CsvImport.school_id == school_id,
            CsvImport.status.in_((ImportStatus.VALIDATED, ImportStatus.HAS_ERRORS)),
        )
    )
    return SchoolDashboardOut(
        students_active=students_active or 0,
        students_pending_activation=pending or 0,
        students_total=total or 0,
        teachers=teachers or 0,
        classes=classes or 0,
        active_codes=codes or 0,
        imports_to_confirm=imports or 0,
    )


async def my_memberships(session: AsyncSession, principal: Principal) -> list[MembershipOut]:
    """A learner's active schools and classes (RLS: their own rows + their active schools)."""
    memberships = (
        await session.execute(
            select(SchoolMembership, School)
            .join(School, School.id == SchoolMembership.school_id)
            .where(
                SchoolMembership.user_id == principal.user_id,
                SchoolMembership.status == MembershipStatus.ACTIVE,
                SchoolMembership.school_id.in_(principal.student_school_ids),
            )
        )
    ).all()
    # Same French ordering as /me (« École » before « Institut »), whatever the DB collation.
    memberships = sorted(memberships, key=lambda row: collation_key(row[1].name))
    if not memberships:
        return []
    classes: dict[uuid.UUID, list[SchoolClass]] = defaultdict(list)
    for cls in (
        await session.execute(
            select(SchoolClass)
            .join(ClassEnrollment, ClassEnrollment.class_id == SchoolClass.id)
            .where(
                ClassEnrollment.user_id == principal.user_id,
                ClassEnrollment.status == EnrollmentStatus.ACTIVE,
                SchoolClass.status == ClassStatus.ACTIVE,
            )
            .order_by(SchoolClass.name)
        )
    ).scalars():
        classes[cls.school_id].append(cls)
    class_ids = [c.id for group in classes.values() for c in group]
    teachers: dict[uuid.UUID, list[str]] = defaultdict(list)
    if class_ids:
        for class_id, first, last in (
            await session.execute(
                select(ClassTeacher.class_id, User.first_name, User.last_name)
                .join(User, User.id == ClassTeacher.teacher_id)
                .where(ClassTeacher.class_id.in_(class_ids), User.status != UserStatus.DELETED)
                .order_by(User.last_name)
            )
        ).all():
            teachers[class_id].append(f"{first} {last}")
    return [
        MembershipOut(
            school_id=school.id,
            school_name=school.name,
            joined_at=membership.joined_at,
            classes=[
                MembershipClassOut(
                    id=c.id,
                    name=c.name,
                    language_code=c.language_code,
                    cefr_level=c.cefr_level,
                    teachers=teachers[c.id],
                )
                for c in classes[school.id]
            ],
        )
        for membership, school in memberships
    ]
