"""Super-admin space (§29, §35, §41): schools, administrators, reference data, settings, audit."""

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.platform.models import AuditLog, Language
from tests.factories import make_school, make_user
from tests.helpers import login, login_as, temporary_password_sent_to

NEW_PASSWORD = "Brand-New-Secret-77"
SCHOOL = {
    "name": "Lycée Ibn Khaldoun",
    "slug": "lycee-ibn-khaldoun",
    "contact_email": "contact@ibn-khaldoun.example.com",
    "languages": ["en", "de"],
}


@pytest.mark.parametrize("role", [UserRole.SCHOOL_ADMIN, UserRole.TEACHER, UserRole.STUDENT])
async def test_platform_api_is_super_admin_only(
    client: AsyncClient, owner_db: AsyncSession, role: UserRole
) -> None:
    school = await make_school(owner_db)
    await login_as(client, owner_db, role, school)
    for method, path in (
        ("GET", "/api/v1/platform/dashboard"),
        ("GET", "/api/v1/platform/schools"),
        ("POST", "/api/v1/platform/schools"),
        ("PATCH", "/api/v1/platform/settings"),
        ("GET", "/api/v1/platform/audit-logs"),
    ):
        resp = await client.request(method, path, json=SCHOOL if method != "GET" else None)
        assert resp.status_code == 403, (method, path, resp.text)


async def test_super_admin_without_mfa_session_is_refused(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    sa = await make_user(owner_db, UserRole.SUPER_ADMIN)
    await client.post(
        "/api/v1/auth/login", json={"login": sa.email, "password": "Correct-Horse-42"}
    )
    resp = await client.get("/api/v1/platform/dashboard")
    assert resp.status_code == 401  # only a pending-MFA cookie, no session


async def test_create_school_then_admin_who_activates_the_account(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    """§41 end to end: SA creates a school and its admin; the admin receives a welcome e-mail,
    logs in with the temporary password, sets their own and reaches their school only."""
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    created = await client.post("/api/v1/platform/schools", json=SCHOOL)
    assert created.status_code == 201, created.text
    school = created.json()
    assert school["status"] == "active" and school["languages"] == ["de", "en"]

    admin = await client.post(
        f"/api/v1/platform/schools/{school['id']}/admins",
        json={
            "email": "directrice@ibn-khaldoun.example.com",
            "first_name": "Selma",
            "last_name": "Kaci",
        },
    )
    assert admin.status_code == 201, admin.text
    assert admin.json()["status"] == "pending_activation"

    temporary = temporary_password_sent_to("directrice@ibn-khaldoun.example.com")
    await login(other_client, "directrice@ibn-khaldoun.example.com", temporary)
    done = await other_client.post(
        "/api/v1/auth/first-login/password",
        json={
            "new_password": NEW_PASSWORD,
            "confirm": {"first_name": "Selma", "last_name": "Kaci"},
        },
    )
    assert done.status_code == 200, done.text
    me = done.json()
    assert me["role"] == "school_admin" and me["school"]["name"] == "Lycée Ibn Khaldoun"

    detail = await client.get(f"/api/v1/platform/schools/{school['id']}")
    assert detail.json()["admins_count"] == 1
    actions = set((await owner_db.execute(select(AuditLog.action))).scalars())
    assert {"school.created", "school.admin_created", "auth.first_login_completed"} <= actions


async def test_school_slug_is_unique_and_languages_must_be_active(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    assert (await client.post("/api/v1/platform/schools", json=SCHOOL)).status_code == 201
    dup = await client.post("/api/v1/platform/schools", json={**SCHOOL, "name": "Autre"})
    assert dup.status_code == 409
    unknown = await client.post(
        "/api/v1/platform/schools", json={**SCHOOL, "slug": "autre-ecole", "languages": ["es"]}
    )
    assert unknown.status_code == 422
    bad_slug = await client.post("/api/v1/platform/schools", json={**SCHOOL, "slug": "Pas Bon"})
    assert bad_slug.status_code == 422


async def test_admin_email_must_be_unused(client: AsyncClient, owner_db: AsyncSession) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    school = await make_school(owner_db)
    existing = await make_user(owner_db, UserRole.STUDENT)
    resp = await client.post(
        f"/api/v1/platform/schools/{school.id}/admins",
        json={"email": existing.email, "first_name": "A", "last_name": "B"},
    )
    assert resp.status_code == 409


async def test_suspending_a_school_ends_staff_sessions_and_blocks_login(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    school = await make_school(owner_db)
    admin = await login_as(other_client, owner_db, UserRole.SCHOOL_ADMIN, school)
    assert (await other_client.get("/api/v1/me")).status_code == 200

    resp = await client.patch(f"/api/v1/platform/schools/{school.id}", json={"status": "suspended"})
    assert resp.status_code == 200 and resp.json()["status"] == "suspended"
    assert (await other_client.get("/api/v1/me")).status_code in (401, 403)
    relogin = await other_client.post(
        "/api/v1/auth/login", json={"login": admin.email, "password": "Correct-Horse-42"}
    )
    assert relogin.json()["code"] == "school_suspended"

    await client.patch(f"/api/v1/platform/schools/{school.id}", json={"status": "active"})
    await login(other_client, admin.email)


async def test_suspend_and_reactivate_an_admin(client: AsyncClient, owner_db: AsyncSession) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    school = await make_school(owner_db)
    admin = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school)
    url = f"/api/v1/platform/schools/{school.id}/admins/{admin.id}"
    assert (await client.patch(url, json={"status": "suspended"})).json()["status"] == "suspended"
    assert (await client.patch(url, json={"status": "active"})).json()["status"] == "active"
    # An admin of another school is not addressable through this school.
    other = await make_school(owner_db, "Autre école")
    wrong = await client.patch(
        f"/api/v1/platform/schools/{other.id}/admins/{admin.id}", json={"status": "suspended"}
    )
    assert wrong.status_code == 404


async def test_reissue_temporary_password_only_before_activation(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    school = await make_school(owner_db)
    created = await client.post(
        f"/api/v1/platform/schools/{school.id}/admins",
        json={"email": "nouvel.admin@example.com", "first_name": "Rym", "last_name": "Z"},
    )
    admin_id = created.json()["id"]
    first = temporary_password_sent_to("nouvel.admin@example.com")
    url = f"/api/v1/platform/schools/{school.id}/admins/{admin_id}/temporary-password"
    assert (await client.post(url)).status_code == 204
    second = temporary_password_sent_to("nouvel.admin@example.com")
    assert first != second
    old = await other_client.post(
        "/api/v1/auth/login", json={"login": "nouvel.admin@example.com", "password": first}
    )
    assert old.status_code == 401
    await login(other_client, "nouvel.admin@example.com", second)

    active = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school)
    url = f"/api/v1/platform/schools/{school.id}/admins/{active.id}/temporary-password"
    assert (await client.post(url)).status_code == 409


async def test_school_list_is_paginated_and_filterable(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    for i in range(5):
        await make_school(owner_db, f"Ecole {i}")
    page1 = (await client.get("/api/v1/platform/schools?limit=3")).json()
    assert len(page1["items"]) == 3 and page1["next_cursor"]
    page2 = (
        await client.get(f"/api/v1/platform/schools?limit=3&cursor={page1['next_cursor']}")
    ).json()
    assert len(page2["items"]) == 2 and page2["next_cursor"] is None
    names = {s["name"] for s in page1["items"] + page2["items"]}
    assert len(names) == 5
    found = (await client.get("/api/v1/platform/schools?q=ecole%203")).json()["items"]
    assert [s["name"] for s in found] == ["Ecole 3"]


async def test_settings_are_validated_and_audited(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    current = (await client.get("/api/v1/platform/settings")).json()
    assert current["lesson_pass_threshold"] == 70
    ok = await client.patch("/api/v1/platform/settings", json={"lesson_pass_threshold": 75})
    assert ok.status_code == 200 and ok.json()["lesson_pass_threshold"] == 75
    assert (await client.get("/api/v1/platform/settings")).json()["lesson_pass_threshold"] == 75
    incoherent = await client.patch("/api/v1/platform/settings", json={"level_down_threshold": 80})
    assert incoherent.status_code == 422
    out_of_bounds = await client.patch(
        "/api/v1/platform/settings", json={"lesson_pass_threshold": 0}
    )
    assert out_of_bounds.status_code == 422
    unknown = await client.patch("/api/v1/platform/settings", json={"surprise": 1})
    assert unknown.status_code == 422
    log = (
        await owner_db.execute(
            select(AuditLog).where(AuditLog.action == "platform.settings_updated")
        )
    ).scalar_one()
    assert log.metadata_ == {"lesson_pass_threshold": {"from": 70.0, "to": 75.0}}


async def test_languages_and_levels(client: AsyncClient, owner_db: AsyncSession) -> None:
    await owner_db.execute(delete(Language).where(Language.code == "es"))  # earlier aborted run
    await owner_db.commit()
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    langs = (await client.get("/api/v1/platform/languages")).json()
    assert {(x["code"], x["is_active"]) for x in langs} == {("de", True), ("en", True)}
    created = await client.post(
        "/api/v1/platform/languages",
        json={"code": "es", "name_fr": "Espagnol", "native_name": "Español"},
    )
    assert created.status_code == 201 and created.json()["is_active"] is False
    voice = await client.patch("/api/v1/platform/languages/en", json={"tts_voice_default": "alloy"})
    assert voice.json()["tts_voice_default"] == "alloy"
    assert (await client.patch("/api/v1/platform/languages/xx", json={})).status_code == 404

    levels = (await client.get("/api/v1/platform/levels")).json()
    assert [lv["code"] for lv in levels] == ["A1", "A2", "B1", "B2", "C1", "C2"]
    renamed = await client.patch("/api/v1/platform/levels/A1", json={"label_fr": "Grand débutant"})
    assert renamed.json()["label_fr"] == "Grand débutant"
    # Reference data is restored for other tests (not truncated between tests).
    await client.patch("/api/v1/platform/levels/A1", json={"label_fr": "Découverte"})
    await client.patch("/api/v1/platform/languages/en", json={"tts_voice_default": None})
    await owner_db.execute(delete(Language).where(Language.code == "es"))
    await owner_db.commit()


async def test_dashboard_counts(client: AsyncClient, owner_db: AsyncSession) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    a, b = await make_school(owner_db, "A"), await make_school(owner_db, "B")
    await make_user(owner_db, UserRole.TEACHER, school=a)
    await make_user(owner_db, UserRole.STUDENT, school=a)
    await make_user(owner_db, UserRole.STUDENT, school=b)
    await make_user(owner_db, UserRole.STUDENT)  # autonomous
    data = (await client.get("/api/v1/platform/dashboard")).json()
    assert data["schools_active"] == 2
    assert data["teachers"] == 1
    assert data["students_in_schools"] == 2
    assert data["autonomous_learners"] == 1


async def test_audit_log_is_filterable_and_hides_secrets(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    sa = await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    await client.post("/api/v1/platform/schools", json=SCHOOL)
    page = (await client.get("/api/v1/platform/audit-logs?action=school.")).json()
    assert [x["action"] for x in page["items"]] == ["school.created"]
    assert page["items"][0]["actor_email"] == sa.email
    everything = (await client.get(f"/api/v1/platform/audit-logs?actor_id={sa.id}")).json()
    assert any(x["action"] == "auth.mfa_enabled" for x in everything["items"])
    for item in everything["items"]:
        assert not any("password" in k or "token" in k for k in item["metadata"])


async def test_deleted_user_is_never_listed_as_admin(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    school = await make_school(owner_db)
    gone = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school)
    user = await owner_db.get(User, gone.id)
    assert user is not None
    user.status = UserStatus.DELETED
    await owner_db.commit()
    admins = (await client.get(f"/api/v1/platform/schools/{school.id}/admins")).json()
    assert admins == []
