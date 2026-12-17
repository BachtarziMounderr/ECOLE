"""Authentication flows (§24, §26, DEC-033, DEC-034, DEC-040)."""

import re
from datetime import timedelta

import pyotp
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.security.passwords import hash_password
from app.integrations.email.sender import get_memory_outbox
from app.modules.identity.models import RefreshToken, User, UserRole, UserStatus
from tests.factories import DEFAULT_PASSWORD, make_school, make_user, suspend_school

NEW_PASSWORD = "Brand-New-Secret-77"


async def login(client: AsyncClient, email: str, password: str = DEFAULT_PASSWORD) -> dict:  # type: ignore[type-arg]
    resp = await client.post("/api/v1/auth/login", json={"login": email, "password": password})
    return {"status": resp.status_code, "json": resp.json()}


async def test_login_success_sets_httponly_cookies_and_me_works(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    resp = await client.post(
        "/api/v1/auth/login", json={"login": student.email, "password": DEFAULT_PASSWORD}
    )
    assert resp.status_code == 200
    set_cookie = " ".join(resp.headers.get_list("set-cookie"))
    assert "__Host-access=" in set_cookie and "HttpOnly" in set_cookie
    assert "SameSite=strict" in set_cookie and "Secure" in set_cookie
    me = await client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["email"] == student.email
    assert me.json()["role"] == "student"


async def test_wrong_password_and_unknown_user_are_indistinguishable(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    wrong = await login(client, student.email, "Not-The-Password-1")
    unknown = await login(client, "nobody@example.com", "Not-The-Password-1")
    assert wrong["status"] == unknown["status"] == 401
    assert wrong["json"]["code"] == unknown["json"]["code"] == "invalid_credentials"


async def test_account_locks_after_five_failures(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    for _ in range(5):
        assert (await login(client, student.email, "Bad-Password-123"))["status"] == 401
    # Even the right password gets the generic 401 while locked: no password oracle.
    locked = await login(client, student.email)
    assert locked["status"] == 401
    assert locked["json"]["code"] == "invalid_credentials"
    fresh = await owner_db.get(User, student.id, populate_existing=True)
    assert fresh is not None and fresh.locked_until is not None


async def test_unauthenticated_me_is_401(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/me")
    assert resp.status_code == 401
    assert resp.headers["content-type"].startswith("application/problem+json")


async def test_mutation_without_csrf_token_is_rejected(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    await login(client, student.email)
    client.event_hooks["request"] = []  # disable automatic CSRF header
    resp = await client.patch("/api/v1/me", json={"first_name": "X"})
    assert resp.status_code == 403
    assert resp.json()["code"] == "csrf_failed"


async def test_temporary_password_first_login_flow(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """§24: temp credentials → forced password change → profile confirmation → access."""
    school = await make_school(owner_db)
    student = await make_user(
        owner_db, UserRole.STUDENT, school=school, password=None, temp_password="TempPass12345"
    )
    first = await login(client, student.email, "TempPass12345")
    assert first["status"] == 200
    assert first["json"]["must_change_password"] is True
    blocked = await client.patch("/api/v1/me", json={"first_name": "X"})
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "password_change_required"
    done = await client.post(
        "/api/v1/auth/first-login/password",
        json={"new_password": NEW_PASSWORD, "confirm": {"first_name": "Amel", "last_name": "B."}},
    )
    assert done.status_code == 200
    assert done.json()["must_change_password"] is False
    assert done.json()["first_name"] == "Amel"
    assert (await client.patch("/api/v1/me", json={"first_name": "Amel"})).status_code == 200
    # Temporary password is single-use; the new one works.
    assert (await login(client, student.email, "TempPass12345"))["status"] == 401
    assert (await login(client, student.email, NEW_PASSWORD))["status"] == 200


async def test_expired_temporary_password_is_refused(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(
        owner_db,
        UserRole.STUDENT,
        password=None,
        temp_password="TempPass12345",
        temp_expires_at=utcnow() - timedelta(minutes=1),
    )
    resp = await login(client, student.email, "TempPass12345")
    assert resp["status"] == 401
    assert resp["json"]["code"] == "temp_password_expired"


async def test_weak_password_rejected_at_first_login(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(
        owner_db, UserRole.STUDENT, password=None, temp_password="TempPass12345"
    )
    await login(client, student.email, "TempPass12345")
    resp = await client.post(
        "/api/v1/auth/first-login/password",
        json={"new_password": "short", "confirm": {"first_name": "A", "last_name": "B"}},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "weak_password"


def _token_from_last_mail(kind: str) -> str:
    mail = next(m for m in reversed(get_memory_outbox().outbox) if m.kind == kind)
    match = re.search(r"token=([A-Za-z0-9_\-]+)", mail.text)
    assert match
    return match.group(1)


SIGNUP = {
    "email": "nadia@example.com",
    "password": NEW_PASSWORD,
    "first_name": "Nadia",
    "last_name": "K.",
    "birth_date": "1995-04-02",
    "accept_terms": True,
}


async def test_autonomous_signup_requires_email_verification(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    resp = await client.post("/api/v1/auth/signup", json=SIGNUP)
    assert resp.status_code == 201
    unverified = await login(client, SIGNUP["email"], NEW_PASSWORD)
    assert unverified["status"] == 403
    assert unverified["json"]["code"] == "email_not_verified"
    token = _token_from_last_mail("email_verification")
    assert (
        await client.post("/api/v1/auth/verify-email", json={"token": token})
    ).status_code == 204
    assert (await login(client, SIGNUP["email"], NEW_PASSWORD))["status"] == 200
    # A verification link is single-use.
    again = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert again.status_code == 410


async def test_signup_with_existing_email_does_not_reveal_or_duplicate(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    existing = await make_user(owner_db, UserRole.STUDENT, email="nadia@example.com")
    resp = await client.post("/api/v1/auth/signup", json=SIGNUP)
    assert resp.status_code == 201
    count = (await owner_db.execute(select(User).where(User.email == existing.email))).all()
    assert len(count) == 1
    assert get_memory_outbox().outbox[-1].kind == "password_reset"


async def test_minor_signup_requires_guardian_consent(client: AsyncClient) -> None:
    minor = {**SIGNUP, "birth_date": f"{utcnow().year - 14}-01-01"}
    resp = await client.post("/api/v1/auth/signup", json=minor)
    assert resp.status_code == 422
    assert resp.json()["code"] == "guardian_consent_required"
    ok = await client.post("/api/v1/auth/signup", json={**minor, "guardian_consent": True})
    assert ok.status_code == 201


async def test_password_reset_revokes_existing_sessions(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    await login(other_client, student.email)  # an existing session elsewhere
    assert (
        await client.post("/api/v1/auth/forgot-password", json={"email": student.email})
    ).status_code == 202
    token = _token_from_last_mail("password_reset")
    resp = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert resp.status_code == 204
    assert (await other_client.post("/api/v1/auth/refresh")).status_code == 401
    assert (await login(client, student.email, NEW_PASSWORD))["status"] == 200


async def test_forgot_password_unknown_email_is_uniform(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert resp.status_code == 202
    assert get_memory_outbox().outbox == []


async def test_refresh_rotates_and_detects_reuse(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    await login(client, student.email)
    old_refresh = client.cookies.get("__Host-refresh")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 204
    assert client.cookies.get("__Host-refresh") != old_refresh
    # Age the revocation beyond the concurrency grace period, then replay the old token.
    await owner_db.execute(
        update(RefreshToken)
        .where(RefreshToken.revoked_at.is_not(None))
        .values(revoked_at=utcnow() - timedelta(minutes=5))
    )
    await owner_db.commit()
    client.cookies.clear()
    reuse = await client.post(
        "/api/v1/auth/refresh", headers={"Cookie": f"__Host-refresh={old_refresh}"}
    )
    assert reuse.status_code == 401
    assert reuse.json()["code"] == "reuse_detected"
    live = (
        await owner_db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == student.id, RefreshToken.revoked_at.is_(None)
            )
        )
    ).all()
    assert live == []  # whole family revoked


async def test_logout_revokes_refresh_token(client: AsyncClient, owner_db: AsyncSession) -> None:
    student = await make_user(owner_db, UserRole.STUDENT)
    await login(client, student.email)
    refresh = client.cookies.get("__Host-refresh")
    assert (await client.post("/api/v1/auth/logout")).status_code == 204
    client.cookies.clear()
    replay = await client.post(
        "/api/v1/auth/refresh", headers={"Cookie": f"__Host-refresh={refresh}"}
    )
    assert replay.status_code == 401
    assert replay.json()["code"] in ("reuse_detected", "token_rotated")


async def test_staff_of_suspended_school_cannot_log_in(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await make_school(owner_db)
    teacher = await make_user(owner_db, UserRole.TEACHER, school=school)
    await suspend_school(owner_db, school.id)
    resp = await login(client, teacher.email)
    assert resp["status"] == 403
    assert resp["json"]["code"] == "school_suspended"


async def test_suspended_account_is_refused(client: AsyncClient, owner_db: AsyncSession) -> None:
    student = await make_user(owner_db, UserRole.STUDENT, status=UserStatus.SUSPENDED)
    assert (await login(client, student.email))["status"] == 403


async def test_super_admin_must_enroll_and_use_totp(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    admin = await make_user(owner_db, UserRole.SUPER_ADMIN)
    first = await login(client, admin.email)
    assert first["status"] == 200
    assert first["json"]["mfa_required"] is True
    assert first["json"]["mfa_setup_required"] is True
    assert (await client.get("/api/v1/me")).status_code == 401  # no session yet
    setup = await client.post("/api/v1/auth/mfa/setup")
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    enabled = await client.post("/api/v1/auth/mfa/enable", json={"totp": pyotp.TOTP(secret).now()})
    assert enabled.status_code == 200
    codes = enabled.json()["recovery_codes"]
    assert len(codes) == 10
    me = await client.get("/api/v1/me")
    assert me.status_code == 200 and me.json()["mfa_enabled"] is True

    # Next login: TOTP required; a recovery code also works once.
    await client.post("/api/v1/auth/logout")
    second = await login(client, admin.email)
    assert second["json"]["mfa_required"] is True and second["json"]["mfa_setup_required"] is False
    bad = await client.post("/api/v1/auth/mfa/verify", json={"totp": "000000"})
    assert bad.status_code == 401
    ok = await client.post("/api/v1/auth/mfa/verify", json={"recovery_code": codes[0]})
    assert ok.status_code == 200
    assert (await client.get("/api/v1/me")).status_code == 200


async def test_super_admin_cannot_disable_mfa(client: AsyncClient, owner_db: AsyncSession) -> None:
    admin = await make_user(owner_db, UserRole.SUPER_ADMIN)
    await login(client, admin.email)
    secret = (await client.post("/api/v1/auth/mfa/setup")).json()["secret"]
    await client.post("/api/v1/auth/mfa/enable", json={"totp": pyotp.TOTP(secret).now()})
    resp = await client.post(
        "/api/v1/auth/mfa/disable",
        json={"password": DEFAULT_PASSWORD, "totp": pyotp.TOTP(secret).now()},
    )
    assert resp.status_code == 403


async def _enroll_mfa(client: AsyncClient, email: str) -> str:
    await login(client, email)
    secret: str = (await client.post("/api/v1/auth/mfa/setup")).json()["secret"]
    await client.post("/api/v1/auth/mfa/enable", json={"totp": pyotp.TOTP(secret).now()})
    await client.post("/api/v1/auth/logout")
    return secret


async def test_totp_code_cannot_be_replayed(client: AsyncClient, owner_db: AsyncSession) -> None:
    admin = await make_user(owner_db, UserRole.SUPER_ADMIN)
    secret = await _enroll_mfa(client, admin.email)
    # The enrollment code's time-step is consumed; the same current code must be refused.
    await login(client, admin.email)
    replay = await client.post("/api/v1/auth/mfa/verify", json={"totp": pyotp.TOTP(secret).now()})
    assert replay.status_code == 401
    future = pyotp.TOTP(secret).at(utcnow() + timedelta(seconds=30))
    assert (await client.post("/api/v1/auth/mfa/verify", json={"totp": future})).status_code == 200


async def test_temporary_password_does_not_skip_mfa(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await make_school(owner_db)
    admin = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school)
    await _enroll_mfa(client, admin.email)
    await owner_db.execute(
        update(User)
        .where(User.id == admin.id)
        .values(
            temp_password_hash=hash_password("TempPass12345"),
            temp_password_expires_at=utcnow() + timedelta(days=1),
        )
    )
    await owner_db.commit()
    resp = await login(client, admin.email, "TempPass12345")
    assert resp["json"]["mfa_required"] is True
    assert (await client.get("/api/v1/me")).status_code == 401


async def test_mfa_failures_lock_the_account(client: AsyncClient, owner_db: AsyncSession) -> None:
    admin = await make_user(owner_db, UserRole.SUPER_ADMIN)
    await _enroll_mfa(client, admin.email)
    await login(client, admin.email)
    codes = []
    for _ in range(5):
        codes.append(
            (await client.post("/api/v1/auth/mfa/verify", json={"totp": "000000"})).status_code
        )
    assert codes[-1] in (401, 429)
    locked = await owner_db.get(User, admin.id, populate_existing=True)
    assert locked is not None and locked.locked_until is not None
