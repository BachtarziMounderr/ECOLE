"""Linking a learner account to a school class (§23, §25, §27, DEC-005, DEC-008).

One account = one role (DEC-005): an e-mail that already belongs to a learner is linked,
never duplicated; an e-mail held by a staff account is refused. Nothing about the learner's
other schools is ever read or returned (DEC-006)."""

import enum
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.ids import uuid7
from app.integrations.email import templates
from app.integrations.email.sender import send_safely
from app.modules.identity.accounts import create_invited_account
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.learning.models import LearnerLanguage, LevelSource
from app.modules.organization.models import (
    ClassEnrollment,
    ClassGroup,
    EnrollmentStatus,
    GroupMember,
    JoinedVia,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
)
from app.modules.schools.models import School


class LinkOutcome(enum.StrEnum):
    CREATED = "created"  # new account, welcome e-mail with a temporary password
    LINKED = "linked"  # existing learner account added to the class
    ALREADY_ENROLLED = "already_enrolled"


@dataclass(frozen=True)
class NewStudent:
    email: str
    first_name: str
    last_name: str
    start_level: str | None = None
    student_number: str | None = None
    guardian_consent_attested: bool = False


def email_unavailable() -> AppError:
    # Same message whatever the reason (staff account, deleted account): no enumeration.
    return AppError(
        409,
        "email_unavailable",
        "Cette adresse e-mail ne peut pas être utilisée pour un compte élève.",
    )


async def find_user_by_email(session: AsyncSession, email: str) -> User | None:
    """Caller must run in an elevated context (accounts are global)."""
    return (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()


async def enroll(
    session: AsyncSession,
    *,
    user: User,
    cls: SchoolClass,
    group: ClassGroup | None,
    via: JoinedVia,
    actor_id: uuid.UUID | None,
    invitation_code_id: uuid.UUID | None = None,
    student_number: str | None = None,
    start_level: str | None = None,
    guardian_consent_attested: bool = False,
    by_admin: bool = False,
) -> bool:
    """Active membership + active enrollment (+ group). Returns False if already enrolled.

    Only a school admin may re-admit a suspended or departed learner; a learner may rejoin a
    school they left with an invitation code (their own choice), never while suspended."""
    now = utcnow()
    membership = (
        await session.execute(
            select(SchoolMembership)
            .where(SchoolMembership.school_id == cls.school_id, SchoolMembership.user_id == user.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if membership is None:
        membership = SchoolMembership(
            id=uuid7(),
            school_id=cls.school_id,
            user_id=user.id,
            status=MembershipStatus.ACTIVE,
            joined_via=via,
            invitation_code_id=invitation_code_id,
            created_by=actor_id,
            joined_at=now,
            student_number=student_number,
        )
        session.add(membership)
    else:
        if membership.status == MembershipStatus.SUSPENDED and not by_admin:
            raise AppError(
                409,
                "membership_suspended",
                "Votre accès à cette école est suspendu. Contactez l'établissement."
                if via == JoinedVia.INVITATION_CODE
                else "Cet élève est suspendu : seul un administrateur peut le réinscrire.",
            )
        if (
            membership.status == MembershipStatus.LEFT
            and not by_admin
            and via != JoinedVia.INVITATION_CODE
        ):
            raise AppError(
                409,
                "membership_left",
                "Cet élève a quitté l'établissement : seul un administrateur peut le réinscrire.",
            )
        if membership.status != MembershipStatus.ACTIVE:
            membership.status = MembershipStatus.ACTIVE
            membership.left_at = None
            membership.joined_at = now
            membership.joined_via = via
            membership.invitation_code_id = invitation_code_id
        if student_number:
            membership.student_number = student_number
    if guardian_consent_attested and actor_id is not None:
        membership.guardian_consent_attested_by = actor_id
        membership.guardian_consent_attested_at = now
    await session.flush()

    enrollment = (
        await session.execute(
            select(ClassEnrollment)
            .where(ClassEnrollment.class_id == cls.id, ClassEnrollment.user_id == user.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    newly = True
    if enrollment is None:
        session.add(
            ClassEnrollment(
                id=uuid7(),
                school_id=cls.school_id,
                class_id=cls.id,
                user_id=user.id,
                status=EnrollmentStatus.ACTIVE,
                enrolled_via=via,
                enrolled_at=now,
            )
        )
    elif enrollment.status == EnrollmentStatus.ACTIVE:
        newly = False
    else:
        enrollment.status = EnrollmentStatus.ACTIVE
        enrollment.enrolled_via = via
        enrollment.enrolled_at = now
        enrollment.left_at = None

    if group is not None:
        member = await session.get(GroupMember, (group.id, user.id))
        if member is None:
            session.add(GroupMember(school_id=cls.school_id, group_id=group.id, user_id=user.id))

    # The class language joins the learner's languages; an existing level is the learner's
    # own (placement, level change) and is never overwritten by a school (DEC-006).
    language = (
        await session.execute(
            select(LearnerLanguage).where(
                LearnerLanguage.user_id == user.id,
                LearnerLanguage.language_code == cls.language_code,
            )
        )
    ).scalar_one_or_none()
    if language is None:
        session.add(
            LearnerLanguage(
                id=uuid7(),
                user_id=user.id,
                language_code=cls.language_code,
                level=start_level or cls.cefr_level,
                level_source=LevelSource.SCHOOL,
            )
        )
    await session.flush()
    return newly


async def create_or_link_student(
    session: AsyncSession,
    *,
    school: School,
    cls: SchoolClass,
    group: ClassGroup | None,
    data: NewStudent,
    via: JoinedVia,
    actor_id: uuid.UUID,
    by_admin: bool,
) -> tuple[LinkOutcome, User]:
    """Caller has authorized the operation and runs it in an elevated context."""
    existing = await find_user_by_email(session, data.email)
    if existing is not None:
        if existing.role != UserRole.STUDENT or existing.status == UserStatus.DELETED:
            raise email_unavailable()
        newly = await enroll(
            session,
            user=existing,
            cls=cls,
            group=group,
            via=via,
            actor_id=actor_id,
            student_number=data.student_number,
            start_level=data.start_level,
            guardian_consent_attested=data.guardian_consent_attested,
            by_admin=by_admin,
        )
        if not newly:
            return LinkOutcome.ALREADY_ENROLLED, existing
        await send_safely(
            templates.added_to_class(existing.email, existing.first_name, school.name, cls.name)
        )
        return LinkOutcome.LINKED, existing
    user = await create_invited_account(
        session,
        role=UserRole.STUDENT,
        school_id=None,
        school_name=school.name,
        email=data.email,
        first_name=data.first_name,
        last_name=data.last_name,
    )
    user.created_by = actor_id
    await enroll(
        session,
        user=user,
        cls=cls,
        group=group,
        via=via,
        actor_id=actor_id,
        student_number=data.student_number,
        start_level=data.start_level,
        guardian_consent_attested=data.guardian_consent_attested,
        by_admin=by_admin,
    )
    return LinkOutcome.CREATED, user


async def leave_class(session: AsyncSession, cls: SchoolClass, user_id: uuid.UUID) -> bool:
    now = utcnow()
    result = await session.execute(
        update(ClassEnrollment)
        .where(
            ClassEnrollment.class_id == cls.id,
            ClassEnrollment.user_id == user_id,
            ClassEnrollment.status == EnrollmentStatus.ACTIVE,
        )
        .values(status=EnrollmentStatus.LEFT, left_at=now)
        .returning(ClassEnrollment.id)
    )
    changed = result.first() is not None
    group_ids = select(ClassGroup.id).where(ClassGroup.class_id == cls.id)
    await session.execute(
        delete(GroupMember).where(
            GroupMember.user_id == user_id, GroupMember.group_id.in_(group_ids)
        )
    )
    return changed


async def leave_school(session: AsyncSession, school_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """DEC-008: the account is kept, access to the school's courses is lost; historical
    results stay with the school."""
    now = utcnow()
    await session.execute(
        update(SchoolMembership)
        .where(SchoolMembership.school_id == school_id, SchoolMembership.user_id == user_id)
        .values(status=MembershipStatus.LEFT, left_at=now)
    )
    await session.execute(
        update(ClassEnrollment)
        .where(
            ClassEnrollment.school_id == school_id,
            ClassEnrollment.user_id == user_id,
            ClassEnrollment.status == EnrollmentStatus.ACTIVE,
        )
        .values(status=EnrollmentStatus.LEFT, left_at=now)
    )
    await session.execute(
        delete(GroupMember).where(
            GroupMember.school_id == school_id, GroupMember.user_id == user_id
        )
    )
