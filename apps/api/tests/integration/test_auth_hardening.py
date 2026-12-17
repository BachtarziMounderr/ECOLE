"""Regression tests for the independent security review of 2026-12-17 (KNOWN_ISSUES/DECISIONS)."""

from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.modules.identity.models import User, UserRole
from tests.factories import DEFAULT_PASSWORD, make_school, make_user

NEW_PASSWORD = "Brand-New-Secret-77"
BAD = "Bad-Password-123"


async def _login(client: AsyncClient, login: str, password: str = DEFAULT_PASSWORD) -> int:
    resp = await client.post("/api/v1/auth/login", json={"login": login, "password": password})
    return resp.status_code


async def test_locked_account_answers_like_unknown_account_to_wrong_passwords(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    for _ in range(5):
        await _login(client, student.email, BAD)
    # Wrong password while locked: same 401 as an unknown login (no enumeration).
    assert await _login(client, student.email, BAD) == 401
    assert await _login(client, "nobody@example.com", BAD) == 401
    # Failures during the lock did not extend it.
    fresh = await owner_db.get(User, student.id, populate_existing=True)
    assert fresh is not None and fresh.failed_login_count == 5


async def test_locks_escalate_per_batch_of_failures(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    await owner_db.execute(
        update(User)
        .where(User.id == student.id)
        .values(failed_login_count=9, locked_until=utcnow() - timedelta(seconds=1))
    )
    await owner_db.commit()
    assert await _login(client, student.email, BAD) == 401  # 10th failure: 2nd lock, 30 min
    fresh = await owner_db.get(User, student.id, populate_existing=True)
    assert fresh is not None and fresh.locked_until is not None
    remaining = fresh.locked_until - utcnow()
    assert timedelta(minutes=29) < remaining <= timedelta(minutes=30)


async def test_lock_escalation_is_capped_at_one_hour(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    await owner_db.execute(update(User).where(User.id == student.id).values(failed_login_count=49))
    await owner_db.commit()
    assert await _login(client, student.email, BAD) == 401  # 50th failure, 10th lock
    fresh = await owner_db.get(User, student.id, populate_existing=True)
    assert fresh is not None and fresh.locked_until is not None
    assert fresh.locked_until - utcnow() <= timedelta(minutes=60)


async def test_failures_from_one_ip_do_not_block_other_accounts(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """A whole class shares one school NAT: one student's typos must not lock the others."""
    student = await make_user(owner_db, UserRole.STUDENT)
    for i in range(40):
        await _login(client, f"ghost{i}@example.com", BAD)
    assert await _login(client, student.email) == 200


async def test_expired_lock_does_not_relock_on_a_single_failure(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    await owner_db.execute(
        update(User)
        .where(User.id == student.id)
        .values(failed_login_count=5, locked_until=utcnow() - timedelta(seconds=1))
    )
    await owner_db.commit()
    # One more failure after expiry must NOT re-lock the account.
    assert await _login(client, student.email, BAD) == 401
    assert await _login(client, student.email) == 200


async def test_first_login_revokes_sessions_opened_with_the_temporary_password(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await make_school(owner_db)
    student = await make_user(
        owner_db, UserRole.STUDENT, school=school, password=None, temp_password="TempPass12345"
    )
    assert await _login(other_client, student.email, "TempPass12345") == 200  # "attacker"
    assert await _login(client, student.email, "TempPass12345") == 200  # real student
    done = await client.post(
        "/api/v1/auth/first-login/password",
        json={"new_password": NEW_PASSWORD, "confirm": {"first_name": "Amel", "last_name": "B."}},
    )
    assert done.status_code == 200
    # The attacker's access token dies immediately, and its refresh token too.
    assert (await other_client.patch("/api/v1/me", json={"first_name": "X"})).status_code == 401
    assert (await other_client.post("/api/v1/auth/refresh")).status_code == 401
    # The student's own session keeps working.
    assert (await client.patch("/api/v1/me", json={"first_name": "Amel"})).status_code == 200


async def test_logout_kills_the_access_token_immediately(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    assert await _login(client, student.email) == 200
    access = client.cookies.get("__Host-access")
    assert (await client.post("/api/v1/auth/logout")).status_code == 204
    resp = await client.get("/api/v1/me", headers={"Cookie": f"__Host-access={access}"})
    assert resp.status_code == 401


async def test_change_password_guessing_is_rate_limited(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    assert await _login(client, student.email) == 200
    codes = []
    for _ in range(6):
        resp = await client.post(
            "/api/v1/auth/change-password",
            json={"current_password": BAD, "new_password": NEW_PASSWORD},
        )
        codes.append(resp.status_code)
    assert codes[:5] == [401] * 5 and codes[5] == 429
