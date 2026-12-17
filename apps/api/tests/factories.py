"""Direct-to-DB builders for tests (owner session, bypasses RLS)."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.core.security.passwords import hash_password
from app.modules.identity.models import STAFF_ROLES, User, UserRole, UserStatus
from app.modules.organization.models import (
    ClassEnrollment,
    JoinedVia,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
)
from app.modules.schools.models import School, SchoolStatus

DEFAULT_PASSWORD = "Correct-Horse-42"


async def make_school(db: AsyncSession, name: str = "École A", **kw: object) -> School:
    school = School(
        id=uuid7(), name=name, slug=f"{name.lower().replace(' ', '-')}-{uuid7().hex[-8:]}"
    )
    for k, v in kw.items():
        setattr(school, k, v)
    db.add(school)
    await db.commit()
    return school


async def make_user(
    db: AsyncSession,
    role: UserRole,
    *,
    school: School | None = None,
    email: str | None = None,
    password: str | None = DEFAULT_PASSWORD,
    status: UserStatus = UserStatus.ACTIVE,
    temp_password: str | None = None,
    temp_expires_at: datetime | None = None,
    verified: bool = True,
) -> User:
    uid = uuid7()
    user = User(
        id=uid,
        role=role,
        school_id=school.id if school and role in STAFF_ROLES else None,
        email=email or f"{role.value}-{uid.hex[-10:]}@example.com",
        password_hash=hash_password(password) if password else None,
        status=status,
        first_name="Test",
        last_name=role.value.title(),
        email_verified_at=utcnow() if verified else None,
    )
    if temp_password:
        user.temp_password_hash = hash_password(temp_password)
        user.temp_password_expires_at = temp_expires_at or utcnow() + timedelta(days=7)
        user.status = UserStatus.PENDING_ACTIVATION
    db.add(user)
    await db.commit()
    if role == UserRole.STUDENT and school is not None:
        db.add(
            SchoolMembership(
                id=uuid7(),
                school_id=school.id,
                user_id=user.id,
                status=MembershipStatus.ACTIVE,
                joined_via=JoinedVia.ADMIN_CREATED,
            )
        )
        await db.commit()
    return user


async def make_class(
    db: AsyncSession,
    school: School,
    name: str = "Anglais B1",
    language: str = "en",
    level: str = "B1",
) -> SchoolClass:
    cls = SchoolClass(
        id=uuid7(), school_id=school.id, name=name, language_code=language, cefr_level=level
    )
    db.add(cls)
    await db.commit()
    return cls


async def enroll(db: AsyncSession, cls: SchoolClass, student: User) -> None:
    db.add(
        ClassEnrollment(
            id=uuid7(),
            school_id=cls.school_id,
            class_id=cls.id,
            user_id=student.id,
            enrolled_via=JoinedVia.ADMIN_CREATED,
        )
    )
    await db.commit()


async def suspend_school(db: AsyncSession, school_id: uuid.UUID) -> None:
    school = await db.get(School, school_id)
    assert school is not None
    school.status = SchoolStatus.SUSPENDED
    await db.commit()
