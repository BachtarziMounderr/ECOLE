"""Invitation codes (§27, DEC-005): a code creates a learner account (or links an existing
one) and enrolls it in the code's class (and group).

Invalid, expired, deactivated or exhausted codes all answer the same 410 (no detail), and
consumption is one atomic UPDATE, so `max_uses` holds under concurrency."""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.authz import Principal, elevated
from app.core.clock import utcnow
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.pagination import Page, decode_cursor, page_of
from app.core.rls import set_rls_context
from app.integrations.email import templates
from app.integrations.email.sender import send_safely
from app.modules.identity.models import User, UserRole
from app.modules.identity.service import (
    create_and_send_email_verification,
    find_user_by_login,
    register_student,
)
from app.modules.organization.models import (
    ClassEnrollment,
    ClassGroup,
    ClassStatus,
    EnrollmentStatus,
    InvitationCode,
    InvitationCodeUse,
    JoinedVia,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
    TeacherPermission,
)
from app.modules.school import scope
from app.modules.school.enrollment import enroll
from app.modules.school.schemas import (
    ClassRef,
    InvitationCreate,
    InvitationOut,
    InvitationPreview,
    InvitationRegenerate,
    InvitationUseOut,
    JoinedOut,
    JoinIn,
    JoinPendingOut,
)
from app.modules.schools.models import School, SchoolStatus

# No 0/O, 1/I/L: codes are read aloud and copied by hand. 12 chars ≈ 59 bits.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
MAX_VALIDITY = timedelta(days=90)  # DEC-055
DEFAULT_VALIDITY = timedelta(days=30)


def new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def normalize(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


CodeStatus = Literal["active", "expired", "exhausted", "inactive"]


def status_of(code: InvitationCode, now: datetime) -> CodeStatus:
    if not code.is_active:
        return "inactive"
    if code.expires_at <= now:
        return "expired"
    if code.use_count >= code.max_uses:
        return "exhausted"
    return "active"


def invalid_code() -> AppError:
    return AppError(
        410,
        "invitation_code_invalid",
        "Ce code d'invitation n'est pas valide. Vérifiez-le ou demandez-en un nouveau à votre "
        "établissement.",
    )


# --- management (school admin, teacher with students.invite on their classes) -----------------


async def _outs(session: AsyncSession, codes: list[InvitationCode]) -> list[InvitationOut]:
    class_ids = {c.class_id for c in codes}
    group_ids = {c.group_id for c in codes if c.group_id}
    classes = {
        c.id: c
        for c in (
            await session.execute(select(SchoolClass).where(SchoolClass.id.in_(class_ids)))
        ).scalars()
    }
    groups = {
        g.id: g.name
        for g in (
            await session.execute(select(ClassGroup).where(ClassGroup.id.in_(group_ids)))
        ).scalars()
    }
    now = utcnow()
    out = []
    for code in codes:
        cls = classes[code.class_id]
        out.append(
            InvitationOut(
                id=code.id,
                code=code.code,
                class_=ClassRef(
                    id=cls.id,
                    name=cls.name,
                    language_code=cls.language_code,
                    cefr_level=cls.cefr_level,
                ),
                group_id=code.group_id,
                group_name=groups.get(code.group_id) if code.group_id else None,
                expires_at=code.expires_at,
                max_uses=code.max_uses,
                use_count=code.use_count,
                status=status_of(code, now),
                created_at=code.created_at,
            )
        )
    return out


async def list_codes(
    session: AsyncSession,
    principal: Principal,
    *,
    limit: int,
    cursor: str | None,
    class_id: uuid.UUID | None,
    active: bool | None,
) -> Page[InvitationOut]:
    scope.require(principal, TeacherPermission.STUDENTS_INVITE)
    stmt = (
        select(InvitationCode)
        .where(InvitationCode.school_id == scope.school_id_of(principal))
        .order_by(InvitationCode.id.desc())
        .limit(limit + 1)
    )
    if principal.role == UserRole.TEACHER:
        stmt = stmt.where(
            InvitationCode.class_id.in_(await scope.teacher_class_ids(session, principal))
        )
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(InvitationCode.id < after)
    if class_id is not None:
        stmt = stmt.where(InvitationCode.class_id == class_id)
    if active is not None:
        now = utcnow()
        usable = (
            InvitationCode.is_active.is_(True)
            & (InvitationCode.expires_at > now)
            & (InvitationCode.use_count < InvitationCode.max_uses)
        )
        stmt = stmt.where(usable if active else ~usable)
    codes = list((await session.execute(stmt)).scalars().all())
    items = await _outs(session, codes)
    return page_of(items, limit, codes[limit - 1].id if len(codes) > limit else None)


def _check_expiry(expires_at: datetime) -> None:
    now = utcnow()
    if expires_at <= now or expires_at > now + MAX_VALIDITY:
        raise AppError(
            422,
            "validation_error",
            "La date d'expiration doit être dans le futur, à 90 jours au plus.",
            errors=[{"field": "expires_at", "code": "out_of_range", "message": ""}],
        )


async def create_code(
    session: AsyncSession, principal: Principal, data: InvitationCreate
) -> InvitationOut:
    cls = await scope.class_in_scope(
        session, principal, data.class_id, permission=TeacherPermission.STUDENTS_INVITE
    )
    scope.require_active_class(cls)
    group = await scope.group_of_class(session, cls, data.group_id)
    _check_expiry(data.expires_at)
    code = InvitationCode(
        id=uuid7(),
        school_id=cls.school_id,
        class_id=cls.id,
        group_id=group.id if group else None,
        code=new_code(),
        expires_at=data.expires_at,
        max_uses=data.max_uses,
        use_count=0,
        is_active=True,
        created_by=principal.user_id,
        created_at=utcnow(),
    )
    session.add(code)
    await session.flush()
    await scope.audit_school(
        session, principal, "school.invitation_created", target_type="invitation", target_id=code.id
    )
    return (await _outs(session, [code]))[0]


async def _code_in_scope(
    session: AsyncSession, principal: Principal, code_id: uuid.UUID
) -> InvitationCode:
    code = await session.get(InvitationCode, code_id)
    if code is None or code.school_id != scope.school_id_of(principal):
        raise not_found()
    await scope.class_in_scope(
        session, principal, code.class_id, permission=TeacherPermission.STUDENTS_INVITE
    )
    return code


async def list_uses(
    session: AsyncSession, principal: Principal, code_id: uuid.UUID
) -> list[InvitationUseOut]:
    """Who joined with this code (most recent first). Learners who have since left are no
    longer visible to the school's staff and drop out of the list; `use_count` keeps the total."""
    code = await _code_in_scope(session, principal, code_id)
    rows = await session.execute(
        select(InvitationCodeUse.used_at, User.id, User.first_name, User.last_name)
        .join(User, User.id == InvitationCodeUse.user_id)
        .join(
            SchoolMembership,
            (SchoolMembership.user_id == User.id) & (SchoolMembership.school_id == code.school_id),
        )
        .where(
            InvitationCodeUse.invitation_code_id == code.id,
            SchoolMembership.status != MembershipStatus.LEFT,
        )
        .order_by(InvitationCodeUse.used_at.desc())
        .limit(500)
    )
    return [
        InvitationUseOut(user_id=uid, first_name=first, last_name=last, used_at=used_at)
        for used_at, uid, first, last in rows.all()
    ]


async def deactivate_code(
    session: AsyncSession, principal: Principal, code_id: uuid.UUID
) -> InvitationOut:
    code = await _code_in_scope(session, principal, code_id)
    if code.is_active:
        code.is_active = False
        code.deactivated_at = utcnow()
        await session.flush()
        await scope.audit_school(
            session,
            principal,
            "school.invitation_deactivated",
            target_type="invitation",
            target_id=code.id,
        )
    return (await _outs(session, [code]))[0]


async def regenerate_code(
    session: AsyncSession, principal: Principal, code_id: uuid.UUID, data: InvitationRegenerate
) -> InvitationOut:
    old = await _code_in_scope(session, principal, code_id)
    cls = await session.get(SchoolClass, old.class_id)
    if cls is None:
        raise not_found()
    scope.require_active_class(cls)
    now = utcnow()
    expires_at = data.expires_at or (
        old.expires_at if old.expires_at > now else now + DEFAULT_VALIDITY
    )
    _check_expiry(expires_at)
    new = InvitationCode(
        id=uuid7(),
        school_id=old.school_id,
        class_id=old.class_id,
        group_id=old.group_id,
        code=new_code(),
        expires_at=expires_at,
        max_uses=data.max_uses or old.max_uses,
        use_count=0,
        is_active=True,
        created_by=principal.user_id,
        created_at=now,
    )
    session.add(new)
    await session.flush()
    old.is_active = False
    old.deactivated_at = old.deactivated_at or now
    old.replaced_by_id = new.id
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.invitation_regenerated",
        target_type="invitation",
        target_id=new.id,
        metadata={"replaces": str(old.id)},
    )
    return (await _outs(session, [new]))[0]


# --- use (public preview, signup with a code, existing learner) -------------------------------


@dataclass(frozen=True)
class UsableCode:
    code: InvitationCode
    cls: SchoolClass
    group: ClassGroup | None
    school: School


async def _usable(session: AsyncSession, raw: str) -> UsableCode | None:
    """Caller runs in the system context (a code reaches across tenants by design)."""
    normalized = normalize(raw)
    if not 4 <= len(normalized) <= 32:
        return None
    code = (
        await session.execute(
            select(InvitationCode).where(
                func.upper(func.regexp_replace(InvitationCode.code, "[^A-Za-z0-9]", "", "g"))
                == normalized
            )
        )
    ).scalar_one_or_none()
    if code is None or status_of(code, utcnow()) != "active":
        return None
    cls = await session.get(SchoolClass, code.class_id)
    school = await session.get(School, code.school_id)
    if (
        cls is None
        or cls.status != ClassStatus.ACTIVE
        or school is None
        or school.status != SchoolStatus.ACTIVE
    ):
        return None
    group = await session.get(ClassGroup, code.group_id) if code.group_id else None
    return UsableCode(code=code, cls=cls, group=group, school=school)


async def preview(session: AsyncSession, raw: str) -> InvitationPreview:
    await set_rls_context(session, role="system")
    usable = await _usable(session, raw)
    if usable is None:
        return InvitationPreview(valid=False)
    return InvitationPreview(
        valid=True,
        school_name=usable.school.name,
        class_name=usable.cls.name,
        language_code=usable.cls.language_code,
    )


async def _consume(
    session: AsyncSession, usable: UsableCode, user: User, ip_hash: str | None
) -> None:
    now = utcnow()
    consumed = await session.execute(
        update(InvitationCode)
        .where(
            InvitationCode.id == usable.code.id,
            InvitationCode.is_active.is_(True),
            InvitationCode.expires_at > now,
            InvitationCode.use_count < InvitationCode.max_uses,
        )
        .values(use_count=InvitationCode.use_count + 1)
        .returning(InvitationCode.id)
    )
    if consumed.first() is None:
        raise invalid_code()
    session.add(
        InvitationCodeUse(
            id=uuid7(),
            school_id=usable.code.school_id,
            invitation_code_id=usable.code.id,
            user_id=user.id,
            used_at=now,
            ip_hash=ip_hash,
        )
    )
    await enroll(
        session,
        user=user,
        cls=usable.cls,
        group=usable.group,
        via=JoinedVia.INVITATION_CODE,
        actor_id=None,
        invitation_code_id=usable.code.id,
    )


async def join_with_code(session: AsyncSession, data: JoinIn, ip_hash: str) -> JoinPendingOut:
    """Public: create a learner account with a code (§27). Same answer whether the e-mail
    already has an account (the owner is told by e-mail to join from their space)."""
    await set_rls_context(session, role="system")
    usable = await _usable(session, data.code)
    if usable is None:
        raise invalid_code()
    out = JoinPendingOut(school_name=usable.school.name, class_name=usable.cls.name)
    user = await register_student(session, data)
    if user is None:
        existing = await find_user_by_login(session, str(data.email))
        if existing is not None:
            await send_safely(
                templates.join_with_existing_account(
                    existing.email, existing.first_name, usable.school.name
                )
            )
        return out
    await _consume(session, usable, user, ip_hash)
    await audit(
        session,
        "auth.join",
        actor_id=user.id,
        actor_role="student",
        school_id=usable.school.id,
        target_type="invitation",
        target_id=usable.code.id,
    )
    await create_and_send_email_verification(session, user)
    return out


async def join_class(
    session: AsyncSession, principal: Principal, raw: str, ip_hash: str
) -> JoinedOut:
    """An existing learner joins a class with a code (DEC-005)."""
    async with elevated(session, principal):
        usable = await _usable(session, raw)
        if usable is None:
            raise invalid_code()
        user = await session.get(User, principal.user_id)
        if user is None:
            raise not_found()
        already = await session.scalar(
            select(ClassEnrollment.id).where(
                ClassEnrollment.class_id == usable.cls.id,
                ClassEnrollment.user_id == user.id,
                ClassEnrollment.status == EnrollmentStatus.ACTIVE,
            )
        )
        if already is not None:
            raise AppError(409, "already_enrolled", "Vous êtes déjà inscrit(e) dans cette classe.")
        await _consume(session, usable, user, ip_hash)
        await audit(
            session,
            "student.joined_class",
            actor_id=user.id,
            actor_role="student",
            school_id=usable.school.id,
            target_type="class",
            target_id=usable.cls.id,
        )
    return JoinedOut(
        school_id=usable.school.id,
        school_name=usable.school.name,
        class_id=usable.cls.id,
        class_name=usable.cls.name,
        group_name=usable.group.name if usable.group else None,
    )
