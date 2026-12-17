"""Row-Level Security: even a query without any application filter cannot cross schools.

Runs as the runtime role (lingua_app, NOBYPASSRLS) exactly like the API does (DEC-030)."""

from collections.abc import AsyncIterator

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.config import get_settings
from app.core.rls import set_rls_context
from app.modules.identity.models import User, UserRole
from app.modules.organization.models import SchoolClass, SchoolMembership
from app.modules.platform.models import AuditLog
from tests.factories import enroll, make_class, make_school, make_user


@pytest.fixture(scope="module")
async def app_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(str(get_settings().database_url))
    yield engine
    await engine.dispose()


async def _classes_visible(engine: AsyncEngine, **ctx: object) -> set[str]:
    async with AsyncSession(engine) as s, s.begin():
        await set_rls_context(s, **ctx)  # type: ignore[arg-type]
        return {c.name for c in (await s.execute(select(SchoolClass))).scalars()}


async def _two_schools(owner_db: AsyncSession) -> dict[str, object]:
    a, b = await make_school(owner_db, "Ecole A"), await make_school(owner_db, "Ecole B")
    ca, cb = await make_class(owner_db, a, "Classe A"), await make_class(owner_db, b, "Classe B")
    admin_a = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=a)
    student_a = await make_user(owner_db, UserRole.STUDENT, school=a)
    student_b = await make_user(owner_db, UserRole.STUDENT, school=b)
    await enroll(owner_db, ca, student_a)
    await enroll(owner_db, cb, student_b)
    return {"a": a, "b": b, "admin_a": admin_a, "student_a": student_a, "student_b": student_b}


async def test_anonymous_context_sees_no_tenant_data(
    app_engine: AsyncEngine, owner_db: AsyncSession
) -> None:
    await _two_schools(owner_db)
    assert await _classes_visible(app_engine, role="anonymous") == set()
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, role="anonymous")
        assert (await s.execute(select(User))).all() == []


async def test_school_admin_sees_only_own_school(
    app_engine: AsyncEngine, owner_db: AsyncSession
) -> None:
    w = await _two_schools(owner_db)
    admin_a: User = w["admin_a"]  # type: ignore[assignment]
    visible = await _classes_visible(
        app_engine, role="school_admin", user_id=admin_a.id, school_id=admin_a.school_id
    )
    assert visible == {"Classe A"}


async def test_school_admin_cannot_write_into_other_school(
    app_engine: AsyncEngine, owner_db: AsyncSession
) -> None:
    w = await _two_schools(owner_db)
    admin_a: User = w["admin_a"]  # type: ignore[assignment]
    school_b = w["b"]
    with pytest.raises(DBAPIError, match="row-level security"):
        async with AsyncSession(app_engine) as s, s.begin():
            await set_rls_context(
                s, role="school_admin", user_id=admin_a.id, school_id=admin_a.school_id
            )
            s.add(
                SchoolClass(
                    school_id=school_b.id,  # type: ignore[attr-defined]
                    name="Intrusion",
                    language_code="en",
                    cefr_level="A1",
                )
            )
            await s.flush()


async def test_student_sees_classes_of_member_schools_only(
    app_engine: AsyncEngine, owner_db: AsyncSession
) -> None:
    w = await _two_schools(owner_db)
    student_a: User = w["student_a"]  # type: ignore[assignment]
    visible = await _classes_visible(
        app_engine,
        role="student",
        user_id=student_a.id,
        student_school_ids=[w["a"].id],  # type: ignore[attr-defined]
    )
    assert visible == {"Classe A"}


async def test_student_cannot_read_other_students_memberships(
    app_engine: AsyncEngine, owner_db: AsyncSession
) -> None:
    w = await _two_schools(owner_db)
    student_a: User = w["student_a"]  # type: ignore[assignment]
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(
            s,
            role="student",
            user_id=student_a.id,
            student_school_ids=[w["a"].id],  # type: ignore[attr-defined]
        )
        rows = (await s.execute(select(SchoolMembership.user_id))).scalars().all()
        users = (await s.execute(select(User.id))).scalars().all()
    assert rows == [student_a.id]
    assert student_a.id in users and w["student_b"].id not in users  # type: ignore[attr-defined]


async def test_audit_log_is_append_only_for_app_role(app_engine: AsyncEngine) -> None:
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, role="system")
        s.add(AuditLog(action="test.event"))
    with pytest.raises(DBAPIError, match="permission denied"):
        async with AsyncSession(app_engine) as s, s.begin():
            await s.execute(text("DELETE FROM audit_logs"))
