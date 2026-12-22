"""School space (§23, §25, §27, §29, §40; RBAC_MATRIX §6 N01 to N07, N12, N21, N24)."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.integrations.email.sender import get_memory_outbox
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.learning.models import LearnerLanguage, LevelSource
from app.modules.organization.models import (
    ClassEnrollment,
    ClassTeacher,
    EnrollmentStatus,
    InvitationCode,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
    TeacherPermission,
    TeacherPermissionGrant,
)
from app.modules.school import imports
from app.modules.schools.models import School, SchoolLanguage
from tests.factories import enroll, make_class, make_school, make_user
from tests.helpers import login, temporary_password_sent_to

API = "/api/v1/school"


async def _school(db: AsyncSession, name: str, languages: tuple[str, ...] = ("en",)) -> School:
    school = await make_school(db, name)
    for code in languages:
        db.add(SchoolLanguage(school_id=school.id, language_code=code, is_active=True))
    await db.commit()
    return school


async def _admin(client: AsyncClient, db: AsyncSession, school: School) -> User:
    user = await make_user(db, UserRole.SCHOOL_ADMIN, school=school)
    await login(client, user.email)
    return user


async def _teacher(
    db: AsyncSession,
    school: School,
    classes: tuple[SchoolClass, ...] = (),
    permissions: tuple[TeacherPermission, ...] = (),
) -> User:
    teacher = await make_user(db, UserRole.TEACHER, school=school)
    for cls in classes:
        db.add(ClassTeacher(school_id=school.id, class_id=cls.id, teacher_id=teacher.id))
    for permission in permissions:
        db.add(
            TeacherPermissionGrant(
                school_id=school.id, teacher_id=teacher.id, permission=permission
            )
        )
    await db.commit()
    return teacher


def _student_body(cls: SchoolClass, email: str, **extra: Any) -> dict[str, Any]:
    return {
        "email": email,
        "first_name": "Nour",
        "last_name": "Hamdi",
        "class_id": str(cls.id),
        **extra,
    }


# --- access -----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [UserRole.STUDENT, UserRole.SUPER_ADMIN])
async def test_school_space_is_staff_only(
    client: AsyncClient, owner_db: AsyncSession, role: UserRole
) -> None:
    school = await _school(owner_db, "École A")
    user = await make_user(owner_db, role, school=school)
    await login(client, user.email)
    for path in ("", "/dashboard", "/students", "/teachers", "/classes"):
        resp = await client.get(API + path)
        assert resp.status_code in (401, 403), (path, resp.text)


async def test_teacher_cannot_use_admin_routes(client: AsyncClient, owner_db: AsyncSession) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school, permissions=tuple(TeacherPermission))
    await login(client, teacher.email)
    for method, path in (
        ("GET", "/teachers"),
        ("POST", "/teachers"),
        ("GET", "/classes"),
        ("POST", "/classes"),
        ("PUT", "/languages"),
        ("GET", "/dashboard"),
    ):
        resp = await client.request(method, API + path, json={} if method != "GET" else None)
        assert resp.status_code == 403, (method, path, resp.text)


# --- teachers & classes -----------------------------------------------------------------------


async def test_admin_manages_teachers_classes_and_groups(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A", ("en", "de"))
    await _admin(client, owner_db, school)

    created = await client.post(
        f"{API}/teachers",
        json={"email": "prof@a.example.com", "first_name": "Karim", "last_name": "Ziani"},
    )
    assert created.status_code == 201, created.text
    teacher = created.json()
    assert teacher["status"] == "pending_activation"
    temporary = temporary_password_sent_to("prof@a.example.com")

    duplicate = await client.post(
        f"{API}/teachers",
        json={"email": "prof@a.example.com", "first_name": "K", "last_name": "Z"},
    )
    assert duplicate.status_code == 409

    perms = await client.put(
        f"{API}/teachers/{teacher['id']}/permissions",
        json={"permissions": ["students.create", "students.invite"]},
    )
    assert perms.status_code == 200, perms.text
    assert perms.json()["permissions"] == ["students.create", "students.invite"]

    refused = await client.post(
        f"{API}/classes",
        json={"name": "Espagnol", "language_code": "es", "cefr_level": "A1"},
    )
    assert refused.status_code == 422

    cls = await client.post(
        f"{API}/classes",
        json={
            "name": "Anglais B1",
            "language_code": "en",
            "cefr_level": "B1",
            "teacher_ids": [teacher["id"]],
        },
    )
    assert cls.status_code == 201, cls.text
    class_id = cls.json()["id"]
    assert [t["id"] for t in cls.json()["teachers"]] == [teacher["id"]]

    group = await client.post(f"{API}/classes/{class_id}/groups", json={"name": "Soir"})
    assert group.status_code == 201
    same_name = await client.post(f"{API}/classes/{class_id}/groups", json={"name": "Soir"})
    assert same_name.status_code == 409

    listed = await client.get(f"{API}/teachers")
    assert listed.json()["items"][0]["classes"][0]["id"] == class_id

    # The teacher sees the class in their own space once activated.
    await login(other_client, "prof@a.example.com", temporary)
    await other_client.post(
        "/api/v1/auth/first-login/password",
        json={
            "new_password": "Brand-New-Secret-77",
            "confirm": {"first_name": "Karim", "last_name": "Ziani"},
        },
    )
    mine = await other_client.get("/api/v1/teach/classes")
    assert mine.status_code == 200 and [c["id"] for c in mine.json()] == [class_id]

    suspended = await client.patch(f"{API}/teachers/{teacher['id']}", json={"status": "suspended"})
    assert suspended.json()["status"] == "suspended"
    assert (await other_client.get("/api/v1/me")).status_code == 401

    archived = await client.patch(f"{API}/classes/{class_id}", json={"status": "archived"})
    assert archived.json()["status"] == "archived"


async def test_language_in_use_cannot_be_disabled(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A", ("en", "de"))
    await make_class(owner_db, school, language="de", level="A1")
    await _admin(client, owner_db, school)
    resp = await client.put(f"{API}/languages", json={"languages": ["en"]})
    assert resp.status_code == 409
    ok = await client.put(f"{API}/languages", json={"languages": ["en", "de"]})
    assert ok.status_code == 200


# --- students ---------------------------------------------------------------------------------


async def test_admin_creates_then_links_a_student(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A", ("en", "de"))
    english = await make_class(owner_db, school)
    german = await make_class(owner_db, school, "Allemand A1", "de", "A1")
    await _admin(client, owner_db, school)

    created = await client.post(
        f"{API}/students",
        json=_student_body(english, "nour@example.com", start_level="A2", student_number="S-1"),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["account"] == "created"
    assert body["student"]["classes"][0]["id"] == str(english.id)
    assert body["student"]["student_number"] == "S-1"
    temporary_password_sent_to("nour@example.com")

    language = (
        await owner_db.execute(select(LearnerLanguage).where(LearnerLanguage.language_code == "en"))
    ).scalar_one()
    assert language.level == "A2" and language.level_source == LevelSource.SCHOOL

    linked = await client.post(f"{API}/students", json=_student_body(german, "NOUR@example.com"))
    assert linked.status_code == 201, linked.text
    assert linked.json()["account"] == "linked"
    assert len(linked.json()["student"]["classes"]) == 2

    again = await client.post(f"{API}/students", json=_student_body(german, "nour@example.com"))
    assert again.status_code == 409 and again.json()["code"] == "already_enrolled"

    teacher = await make_user(owner_db, UserRole.TEACHER, school=school)
    staff = await client.post(f"{API}/students", json=_student_body(english, teacher.email))
    assert staff.status_code == 409 and staff.json()["code"] == "email_unavailable"

    mismatch = await client.post(
        f"{API}/students", json=_student_body(english, "x@example.com", language_code="de")
    )
    assert mismatch.status_code == 422


async def test_existing_learner_of_another_school_is_linked_without_leaking(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """N21: the e-mail exists in school B → linked to A; nothing about B is returned."""
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    cls_b = await make_class(owner_db, school_b, "Classe secrète B")
    learner = await make_user(owner_db, UserRole.STUDENT, school=school_b)
    await enroll(owner_db, cls_b, learner)
    cls_a = await make_class(owner_db, school_a)
    await _admin(client, owner_db, school_a)

    resp = await client.post(f"{API}/students", json=_student_body(cls_a, learner.email))
    assert resp.status_code == 201
    assert resp.json()["account"] == "linked"
    assert "Classe secrète B" not in resp.text and str(school_b.id) not in resp.text
    mails = [m for m in get_memory_outbox().outbox if m.to == learner.email]
    assert mails and mails[-1].kind == "added_to_class"


async def test_identity_is_editable_only_before_activation(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """N24 + DEC-006."""
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    active = await make_user(owner_db, UserRole.STUDENT, school=school)
    await _admin(client, owner_db, school)

    refused = await client.patch(f"{API}/students/{active.id}", json={"first_name": "Autre"})
    assert refused.status_code == 403 and refused.json()["code"] == "profile_owned_by_student"
    number = await client.patch(f"{API}/students/{active.id}", json={"student_number": "N-9"})
    assert number.status_code == 200 and number.json()["student_number"] == "N-9"

    created = await client.post(f"{API}/students", json=_student_body(cls, "old@example.com"))
    pending_id = created.json()["student"]["id"]
    fixed = await client.patch(
        f"{API}/students/{pending_id}", json={"email": "new@example.com", "last_name": "Haddad"}
    )
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["email"] == "new@example.com"
    temporary_password_sent_to("new@example.com")  # a fresh temporary password

    resent = await client.post(f"{API}/students/{pending_id}/resend-welcome")
    assert resent.status_code == 202
    already = await client.post(f"{API}/students/{active.id}/resend-welcome")
    assert already.status_code == 409


async def test_student_leaving_keeps_the_account(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    """DEC-008: membership and enrollments become `left`; the account stays usable."""
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    student = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, cls, student)
    await _admin(client, owner_db, school)
    await login(other_client, student.email)
    assert len((await other_client.get("/api/v1/me/memberships")).json()) == 1

    resp = await client.post(f"{API}/students/{student.id}/leave", json={"reason": "Déménagement"})
    assert resp.status_code == 204
    membership = (
        await owner_db.execute(
            select(SchoolMembership).where(SchoolMembership.user_id == student.id)
        )
    ).scalar_one()
    enrollment = (
        await owner_db.execute(select(ClassEnrollment).where(ClassEnrollment.user_id == student.id))
    ).scalar_one()
    await owner_db.refresh(membership)
    await owner_db.refresh(enrollment)
    assert membership.status == MembershipStatus.LEFT and enrollment.status == EnrollmentStatus.LEFT
    assert (await other_client.get("/api/v1/me")).status_code == 200
    assert (await other_client.get("/api/v1/me/memberships")).json() == []

    listed = await client.get(f"{API}/students", params={"status": "left"})
    assert [s["id"] for s in listed.json()["items"]] == [str(student.id)]


# --- teachers' delegated permissions (N03, N04, N06, N07) -------------------------------------


async def test_teacher_permissions_and_class_scope(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A", ("en", "de"))
    mine = await make_class(owner_db, school)
    other = await make_class(owner_db, school, "Allemand A1", "de", "A1")
    stranger = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, other, stranger)
    teacher = await _teacher(owner_db, school, (mine,))
    await login(client, teacher.email)

    no_perm = await client.post(f"{API}/students", json=_student_body(mine, "a@example.com"))
    assert no_perm.status_code == 403 and no_perm.json()["code"] == "permission_denied"
    # Without students.invite a teacher only sees the codes of classes they opened (DEC-084).
    no_codes = await client.get(f"{API}/invitation-codes")
    assert no_codes.status_code == 200 and no_codes.json()["items"] == []
    assert (await _code_response(client, mine)).status_code == 403
    assert (await client.get(f"{API}/imports")).status_code == 403

    owner_db.add(
        TeacherPermissionGrant(
            school_id=school.id,
            teacher_id=teacher.id,
            permission=TeacherPermission.STUDENTS_CREATE,
        )
    )
    await owner_db.commit()
    ok = await client.post(f"{API}/students", json=_student_body(mine, "a@example.com"))
    assert ok.status_code == 201, ok.text
    outside = await client.post(f"{API}/students", json=_student_body(other, "b@example.com"))
    assert outside.status_code == 404

    assert (await client.get(f"{API}/classes/{other.id}")).status_code == 404
    assert (await client.get(f"{API}/classes/{other.id}/students")).status_code == 404
    assert (await client.get(f"{API}/students/{stranger.id}")).status_code == 404
    listed = await client.get(f"{API}/students")
    assert [s["email"] for s in listed.json()["items"]] == ["a@example.com"]


# --- invitation codes -------------------------------------------------------------------------


async def _code(client: AsyncClient, cls: SchoolClass, **extra: Any) -> dict[str, Any]:
    resp = await client.post(
        f"{API}/invitation-codes",
        json={
            "class_id": str(cls.id),
            "expires_at": (utcnow() + timedelta(days=30)).isoformat(),
            "max_uses": 2,
            **extra,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _code_response(client: AsyncClient, cls: SchoolClass) -> Any:
    return await client.post(
        f"{API}/invitation-codes",
        json={
            "class_id": str(cls.id),
            "expires_at": (utcnow() + timedelta(days=30)).isoformat(),
            "max_uses": 2,
        },
    )


JOIN = {
    "email": "lina@example.com",
    "password": "Violet-Harbour-Kite-93",
    "first_name": "Lina",
    "last_name": "Mansouri",
    "birth_date": "2000-04-02",
    "accept_terms": True,
}


async def test_join_with_code_creates_and_enrolls(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    await _admin(client, owner_db, school)
    code = await _code(client, cls)
    assert code["status"] == "active"

    preview = await other_client.get(
        f"/api/v1/auth/invitation-codes/{code['code'].lower()}/preview"
    )
    assert preview.json() == {
        "valid": True,
        "school_name": "École A",
        "class_name": "Anglais B1",
        "language_code": "en",
    }
    bad = await other_client.get("/api/v1/auth/invitation-codes/ZZZZ-ZZZZ-ZZZZ/preview")
    assert bad.json() == {
        "valid": False,
        "school_name": None,
        "class_name": None,
        "language_code": None,
    }

    joined = await other_client.post("/api/v1/auth/join", json={**JOIN, "code": code["code"]})
    assert joined.status_code == 201, joined.text
    assert joined.json() == {
        "pending_verification": True,
        "school_name": "École A",
        "class_name": "Anglais B1",
    }
    user = (await owner_db.execute(select(User).where(User.email == JOIN["email"]))).scalar_one()
    assert user.status == UserStatus.PENDING_ACTIVATION and user.role == UserRole.STUDENT
    enrollment = (
        await owner_db.execute(select(ClassEnrollment).where(ClassEnrollment.user_id == user.id))
    ).scalar_one()
    assert enrollment.class_id == cls.id
    assert any(m.kind == "email_verification" for m in get_memory_outbox().outbox)

    # Same e-mail again: identical answer, no second account, code not consumed.
    again = await other_client.post("/api/v1/auth/join", json={**JOIN, "code": code["code"]})
    assert again.status_code == 201 and again.json() == joined.json()
    stored = await owner_db.get(InvitationCode, code["id"], populate_existing=True)
    assert stored is not None and stored.use_count == 1
    assert get_memory_outbox().outbox[-1].kind == "join_existing"


async def test_invalid_codes_are_refused_without_consuming(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    """N12: expired, deactivated, exhausted → 410 invitation_code_invalid, use_count kept."""
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    await _admin(client, owner_db, school)

    deactivated = await _code(client, cls)
    resp = await client.post(f"{API}/invitation-codes/{deactivated['id']}/deactivate")
    assert resp.json()["status"] == "inactive"

    expired = await _code(client, cls)
    row = await owner_db.get(InvitationCode, expired["id"])
    assert row is not None
    row.expires_at = utcnow() - timedelta(minutes=1)
    await owner_db.commit()

    exhausted = await _code(client, cls, max_uses=1)
    first = await other_client.post(
        "/api/v1/auth/join", json={**JOIN, "email": "one@example.com", "code": exhausted["code"]}
    )
    assert first.status_code == 201

    for code in (deactivated, expired, exhausted):
        resp = await other_client.post(
            "/api/v1/auth/join", json={**JOIN, "email": "two@example.com", "code": code["code"]}
        )
        assert resp.status_code == 410 and resp.json()["code"] == "invitation_code_invalid"
    assert (
        await owner_db.execute(select(User).where(User.email == "two@example.com"))
    ).scalar_one_or_none() is None

    regenerated = await client.post(f"{API}/invitation-codes/{exhausted['id']}/regenerate", json={})
    assert regenerated.status_code == 201 and regenerated.json()["code"] != exhausted["code"]
    fresh = await other_client.post(
        "/api/v1/auth/join",
        json={**JOIN, "email": "two@example.com", "code": regenerated.json()["code"]},
    )
    assert fresh.status_code == 201

    too_far = await client.post(
        f"{API}/invitation-codes",
        json={
            "class_id": str(cls.id),
            "expires_at": (utcnow() + timedelta(days=200)).isoformat(),
            "max_uses": 5,
        },
    )
    assert too_far.status_code == 422


async def test_existing_learner_joins_a_class_with_a_code(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    learner = await make_user(owner_db, UserRole.STUDENT)  # autonomous
    await _admin(client, owner_db, school)
    code = await _code(client, cls)

    await login(other_client, learner.email)
    joined = await other_client.post("/api/v1/me/join-class", json={"code": code["code"]})
    assert joined.status_code == 200, joined.text
    assert joined.json()["class_name"] == "Anglais B1"
    again = await other_client.post("/api/v1/me/join-class", json={"code": code["code"]})
    assert again.status_code == 409 and again.json()["code"] == "already_enrolled"

    # A fresh session carries the new school membership.
    await login(other_client, learner.email)
    memberships = (await other_client.get("/api/v1/me/memberships")).json()
    assert memberships[0]["school_name"] == "École A"
    assert memberships[0]["classes"][0]["name"] == "Anglais B1"

    staff = await other_client.post("/api/v1/me/join-class", json={"code": "nope"})
    assert staff.status_code == 410


async def test_teacher_with_invite_permission_manages_codes_of_their_classes(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A", ("en", "de"))
    mine = await make_class(owner_db, school)
    other = await make_class(owner_db, school, "Allemand A1", "de", "A1")
    teacher = await _teacher(owner_db, school, (mine,), (TeacherPermission.STUDENTS_INVITE,))
    await login(client, teacher.email)
    await _code(client, mine)
    resp = await client.post(
        f"{API}/invitation-codes",
        json={
            "class_id": str(other.id),
            "expires_at": (utcnow() + timedelta(days=3)).isoformat(),
            "max_uses": 3,
        },
    )
    assert resp.status_code == 404
    listed = await client.get(f"{API}/invitation-codes")
    assert [c["class"]["id"] for c in listed.json()["items"]] == [str(mine.id)]


# --- CSV import -------------------------------------------------------------------------------


CSV_OK = (
    "email;first_name;last_name;class;group;language;level;student_number\n"
    "amel@example.com;Amel;Saidi;anglais  b1;;en;A2;S-1\n"
    "{linked};Déjà;Inscrit;Anglais B1;;;;\n"
)


async def test_csv_import_validates_then_creates_in_the_worker(
    client: AsyncClient, owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    queued: list[tuple[str, ...]] = []

    async def fake_enqueue(function: str, *args: str) -> None:
        queued.append((function, *args))

    monkeypatch.setattr("app.modules.school.router.enqueue", fake_enqueue)
    school = await _school(owner_db, "École A")
    await make_class(owner_db, school)
    existing = await make_user(owner_db, UserRole.STUDENT)
    await _admin(client, owner_db, school)

    template = await client.get(f"{API}/imports/template")
    assert template.status_code == 200 and template.text.lstrip("\ufeff").startswith("email,")

    content = CSV_OK.format(linked=existing.email) + (
        "pas-un-email;=HYPERLINK(1);X;Inconnue;;;Z9;\namel@example.com;A;B;Anglais B1;;;;\n"
    )
    upload = await client.post(
        f"{API}/imports",
        files={"file": ("eleves.csv", content.encode("utf-8-sig"), "text/csv")},
    )
    assert upload.status_code == 201, upload.text
    report = upload.json()
    assert report["status"] == "has_errors"
    statuses = [r["status"] for r in report["rows"]]
    assert statuses == [
        "duplicate_in_file",
        "existing_account_will_link",
        "error",
        "duplicate_in_file",
    ]
    codes = {e["code"] for e in report["rows"][2]["errors"]}
    assert {"invalid_email", "class_not_found", "invalid_level"} <= codes

    csv_report = await client.get(f"{API}/imports/{report['id']}/report")
    assert "'=HYPERLINK(1)" in csv_report.text

    refused = await client.post(f"{API}/imports/{report['id']}/confirm", json={})
    assert refused.status_code == 409 and refused.json()["code"] == "has_errors"
    confirmed = await client.post(
        f"{API}/imports/{report['id']}/confirm",
        json={"skip_error_rows": True, "guardian_consent_attested": True},
    )
    assert confirmed.status_code == 202, confirmed.text
    assert queued == [("process_csv_import", report["id"])]
    again = await client.post(
        f"{API}/imports/{report['id']}/confirm",
        json={"skip_error_rows": True, "guardian_consent_attested": True},
    )
    assert again.status_code == 409 and again.json()["code"] == "already_confirmed"

    result = await imports.process_csv_import({}, report["id"])
    assert result == {"created": 0, "linked": 1, "already_enrolled": 0, "failed": 0, "skipped": 3}
    done = await client.get(f"{API}/imports/{report['id']}")
    assert done.json()["status"] == "completed"


async def test_csv_import_creates_accounts(
    client: AsyncClient, owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.modules.school.router.enqueue", _noop)
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    admin = await _admin(client, owner_db, school)
    content = (
        "email,first_name,last_name,class,level\n"
        "amel@example.com,Amel,Saidi,Anglais B1,A2\n"
        "yanis@example.com,Yanis,Amrani,Anglais B1,\n"
    )
    upload = await client.post(
        f"{API}/imports", files={"file": ("eleves.csv", content.encode(), "text/csv")}
    )
    assert upload.json()["status"] == "validated", upload.text
    no_consent = await client.post(f"{API}/imports/{upload.json()['id']}/confirm", json={})
    assert no_consent.status_code == 422 and no_consent.json()["code"] == "consent_required"
    await client.post(
        f"{API}/imports/{upload.json()['id']}/confirm", json={"guardian_consent_attested": True}
    )
    result = await imports.process_csv_import({}, upload.json()["id"])
    assert result["created"] == 2
    # DEC-040 / REQ-CSV-014: the attestation is stored, timestamped, on each membership.
    memberships = (
        (
            await owner_db.execute(
                select(SchoolMembership).where(SchoolMembership.school_id == school.id)
            )
        )
        .scalars()
        .all()
    )
    assert len(memberships) == 2
    assert all(m.guardian_consent_attested_by == admin.id for m in memberships)
    assert all(m.guardian_consent_attested_at is not None for m in memberships)
    temporary_password_sent_to("amel@example.com")
    count = (
        await owner_db.execute(select(ClassEnrollment).where(ClassEnrollment.class_id == cls.id))
    ).all()
    assert len(count) == 2


async def _noop(*_args: object) -> None:
    return None


async def test_csv_upload_rejects_bad_files(client: AsyncClient, owner_db: AsyncSession) -> None:
    school = await _school(owner_db, "École A")
    await _admin(client, owner_db, school)
    cases = (
        (("eleves.txt", b"email\n", "text/plain"), 415),
        (("eleves.csv", b"email,first_name\n", "text/csv"), 422),
        (("eleves.csv", "é".encode("latin-1"), "text/csv"), 422),
        (("eleves.csv", b"x" * (imports.MAX_BYTES + 10), "text/csv"), 413),
    )
    for file, expected in cases:
        resp = await client.post(f"{API}/imports", files={"file": file})
        assert resp.status_code == expected, (file[0], resp.text)


# --- cross-school isolation (N01, N02) --------------------------------------------------------


async def test_admin_cannot_reach_another_school(
    client: AsyncClient,
    other_client: AsyncClient,
    owner_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.modules.school.router.enqueue", _noop)
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    cls_b = await make_class(owner_db, school_b)
    student_b = await make_user(owner_db, UserRole.STUDENT, school=school_b)
    await enroll(owner_db, cls_b, student_b)
    teacher_b = await make_user(owner_db, UserRole.TEACHER, school=school_b)

    # School B's admin creates a code, a group and an import.
    await _admin(other_client, owner_db, school_b)
    code_b = await _code(other_client, cls_b)
    group_b = (
        await other_client.post(f"{API}/classes/{cls_b.id}/groups", json={"name": "G"})
    ).json()["groups"][0]
    import_b = await other_client.post(
        f"{API}/imports",
        files={"file": ("e.csv", b"email,first_name,last_name,class\n", "text/csv")},
    )
    assert import_b.status_code == 422  # header only; create a real one below
    import_b = await other_client.post(
        f"{API}/imports",
        files={
            "file": (
                "e.csv",
                b"email,first_name,last_name,class\nz@example.com,Z,Z,Anglais B1\n",
                "text/csv",
            )
        },
    )
    import_id = import_b.json()["id"]

    await _admin(client, owner_db, school_a)
    attempts = (
        ("GET", f"/classes/{cls_b.id}", None),
        ("PATCH", f"/classes/{cls_b.id}", {"name": "Volée"}),
        ("PUT", f"/classes/{cls_b.id}/teachers", {"teacher_ids": []}),
        ("GET", f"/classes/{cls_b.id}/students", None),
        ("POST", f"/classes/{cls_b.id}/students", {"user_ids": [str(student_b.id)]}),
        ("DELETE", f"/classes/{cls_b.id}/students/{student_b.id}", None),
        ("POST", f"/classes/{cls_b.id}/groups", {"name": "X"}),
        ("PATCH", f"/groups/{group_b['id']}", {"name": "X"}),
        ("DELETE", f"/groups/{group_b['id']}", None),
        ("PUT", f"/groups/{group_b['id']}/members", {"user_ids": []}),
        ("GET", f"/students/{student_b.id}", None),
        ("PATCH", f"/students/{student_b.id}", {"student_number": "X"}),
        ("POST", f"/students/{student_b.id}/leave", {}),
        ("POST", f"/students/{student_b.id}/resend-welcome", None),
        ("POST", f"/students/{student_b.id}/send-password-reset", None),
        ("PATCH", f"/teachers/{teacher_b.id}", {"status": "suspended"}),
        ("PUT", f"/teachers/{teacher_b.id}/permissions", {"permissions": []}),
        ("POST", f"/teachers/{teacher_b.id}/temporary-password", None),
        ("POST", f"/invitation-codes/{code_b['id']}/deactivate", None),
        ("POST", f"/invitation-codes/{code_b['id']}/regenerate", {}),
        ("GET", f"/imports/{import_id}", None),
        ("GET", f"/imports/{import_id}/report", None),
        ("POST", f"/imports/{import_id}/confirm", {"skip_error_rows": True}),
        ("POST", "/students", _student_body(cls_b, "intrus@example.com")),
        (
            "POST",
            "/invitation-codes",
            {
                "class_id": str(cls_b.id),
                "expires_at": (utcnow() + timedelta(days=3)).isoformat(),
                "max_uses": 3,
            },
        ),
    )
    for method, path, body in attempts:
        resp = await client.request(method, API + path, json=body)
        assert resp.status_code == 404, (method, path, resp.status_code, resp.text)

    # Lists never show B's rows; a forged school_id in a body is rejected.
    for path in ("/students", "/teachers", "/classes", "/invitation-codes", "/imports"):
        resp = await client.get(API + path)
        assert resp.json()["items"] == [], path
    forged = await client.post(
        f"{API}/classes",
        json={
            "name": "C",
            "language_code": "en",
            "cefr_level": "A1",
            "school_id": str(school_b.id),
        },
    )
    assert forged.status_code == 422

    # Nothing changed in B.
    await owner_db.refresh(cls_b)
    assert cls_b.name == "Anglais B1"
    stored = await owner_db.get(InvitationCode, code_b["id"], populate_existing=True)
    assert stored is not None and stored.is_active
    teacher = await owner_db.get(User, teacher_b.id, populate_existing=True)
    assert teacher is not None and teacher.status == UserStatus.ACTIVE


async def test_teacher_login_returns_delegated_permissions(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """The space navigation is built from the login answer: it must carry the grants."""
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school, permissions=(TeacherPermission.STUDENTS_INVITE,))
    resp = await client.post(
        "/api/v1/auth/login", json={"login": teacher.email, "password": "Correct-Horse-42"}
    )
    assert resp.json()["user"]["permissions"] == ["students.invite"]


# --- security review fixes (Phase 5) ----------------------------------------------------------


async def test_school_cannot_take_over_another_schools_pending_account(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    """School B links a pending account created by school A: it may neither change its
    e-mail/identity nor reissue its credentials (account takeover)."""
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    cls_a, cls_b = await make_class(owner_db, school_a), await make_class(owner_db, school_b)
    await _admin(client, owner_db, school_a)
    created = await client.post(f"{API}/students", json=_student_body(cls_a, "pending@example.com"))
    assert created.json()["account"] == "created"
    victim_id = created.json()["student"]["id"]

    await _admin(other_client, owner_db, school_b)
    linked = await other_client.post(
        f"{API}/students", json=_student_body(cls_b, "pending@example.com")
    )
    assert linked.status_code == 201 and linked.json()["account"] == "linked"
    for body in ({"email": "attacker@example.com"}, {"first_name": "Autre"}):
        refused = await other_client.patch(f"{API}/students/{victim_id}", json=body)
        assert refused.status_code == 403, refused.text
        assert refused.json()["code"] == "profile_owned_by_student"
    resend = await other_client.post(f"{API}/students/{victim_id}/resend-welcome")
    assert resend.status_code == 403
    assert not [m for m in get_memory_outbox().outbox if m.to == "attacker@example.com"]
    victim = await owner_db.get(User, victim_id)
    assert victim is not None
    await owner_db.refresh(victim)
    assert victim.email == "pending@example.com"
    # Now shared by two schools, the account is no longer school A's to edit either.
    shared = await client.patch(f"{API}/students/{victim_id}", json={"first_name": "Autre"})
    assert shared.status_code == 403


async def test_school_sees_activity_of_its_own_class_languages_only(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    student = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, cls, student)
    in_class = utcnow() - timedelta(days=3)
    for code, when in (("en", in_class), ("de", utcnow())):  # de: autonomous, later
        owner_db.add(
            LearnerLanguage(
                user_id=student.id,
                language_code=code,
                level="A2",
                level_source=LevelSource.PLACEMENT,
                last_activity_at=when,
            )
        )
    await owner_db.commit()
    await _admin(client, owner_db, school)

    detail = (await client.get(f"{API}/students/{student.id}")).json()
    assert "last_login_at" not in detail
    assert detail["last_activity_at"].startswith(in_class.isoformat()[:19])
    listed = (await client.get(f"{API}/students")).json()["items"]
    assert listed[0]["last_activity_at"] == detail["last_activity_at"]


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (MembershipStatus.SUSPENDED, "membership_suspended"),
        (MembershipStatus.LEFT, "membership_left"),
    ],
)
async def test_only_the_admin_readmits_a_suspended_or_departed_learner(
    client: AsyncClient,
    other_client: AsyncClient,
    owner_db: AsyncSession,
    status: MembershipStatus,
    code: str,
) -> None:
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    student = await make_user(owner_db, UserRole.STUDENT, school=school)
    membership = (
        await owner_db.execute(
            select(SchoolMembership).where(SchoolMembership.user_id == student.id)
        )
    ).scalar_one()
    membership.status = status
    await owner_db.commit()
    teacher = await _teacher(owner_db, school, (cls,), (TeacherPermission.STUDENTS_CREATE,))
    await login(other_client, teacher.email)

    refused = await other_client.post(f"{API}/students", json=_student_body(cls, student.email))
    assert refused.status_code == 409 and refused.json()["code"] == code
    await _admin(client, owner_db, school)
    readmitted = await client.post(f"{API}/students", json=_student_body(cls, student.email))
    assert readmitted.status_code == 201, readmitted.text


async def test_csv_import_rechecks_the_teachers_rights(
    client: AsyncClient, owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.modules.school.router.enqueue", _noop)
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    teacher = await _teacher(owner_db, school, (cls,), (TeacherPermission.STUDENTS_IMPORT_CSV,))
    await login(client, teacher.email)
    content = b"email,first_name,last_name,class\namel@example.com,Amel,Saidi,Anglais B1\n"

    # Unassigned between upload and confirmation: refused.
    first = await client.post(f"{API}/imports", files={"file": ("a.csv", content, "text/csv")})
    assert first.json()["status"] == "validated", first.text
    assignment = (
        await owner_db.execute(select(ClassTeacher).where(ClassTeacher.teacher_id == teacher.id))
    ).scalar_one()
    await owner_db.delete(assignment)
    await owner_db.commit()
    refused = await client.post(
        f"{API}/imports/{first.json()['id']}/confirm", json={"guardian_consent_attested": True}
    )
    assert refused.status_code == 409 and refused.json()["code"] == "class_unavailable"

    # Permission withdrawn between confirmation and processing: the worker creates nothing.
    owner_db.add(ClassTeacher(school_id=school.id, class_id=cls.id, teacher_id=teacher.id))
    await owner_db.commit()
    second = await client.post(f"{API}/imports", files={"file": ("b.csv", content, "text/csv")})
    confirmed = await client.post(
        f"{API}/imports/{second.json()['id']}/confirm", json={"guardian_consent_attested": True}
    )
    assert confirmed.status_code == 202, confirmed.text
    grant = (
        await owner_db.execute(
            select(TeacherPermissionGrant).where(TeacherPermissionGrant.teacher_id == teacher.id)
        )
    ).scalar_one()
    await owner_db.delete(grant)
    await owner_db.commit()
    result = await imports.process_csv_import({}, second.json()["id"])
    assert result["created"] == 0 and result["failed"] == 1
    assert not (
        await owner_db.execute(select(ClassEnrollment).where(ClassEnrollment.class_id == cls.id))
    ).all()


# --- settings, suspension, code history (ADM-007, ADM-003, INV-010) ---------------------------


async def test_admin_edits_name_timezone_and_contact(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    await _admin(client, owner_db, school)
    bad = await client.patch(f"{API}/settings", json={"timezone": "Mars/Olympus"})
    assert bad.status_code == 422
    resp = await client.patch(
        f"{API}/settings",
        json={"name": "  Lycée Horizon ", "timezone": "Europe/Paris", "contact_email": None},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Lycée Horizon" and resp.json()["timezone"] == "Europe/Paris"
    logs = (await client.get(f"{API}/audit-logs")).json()["items"]
    entry = next(e for e in logs if e["action"] == "school.settings_updated")
    assert entry["metadata"]["name"] == {"old": "École A", "new": "Lycée Horizon"}


async def test_school_appearance_reaches_every_space(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    school.settings = {"ai_budget": {"monthly_usd": 5}}
    await owner_db.commit()
    cls = await make_class(owner_db, school)
    student = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, cls, student)
    await _admin(client, owner_db, school)
    default = (await client.get(API)).json()["appearance"]
    assert default == {"accent": "petrole", "photo": "library"}

    for bad in ({"accent": "#ff0000"}, {"accent": "indigo", "photo": "https://x.y/z.jpg"}):
        refused = await client.patch(f"{API}/settings", json={"appearance": bad})
        assert refused.status_code == 422
    resp = await client.patch(
        f"{API}/settings", json={"appearance": {"accent": "bordeaux", "photo": "classroom"}}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["appearance"] == {"accent": "bordeaux", "photo": "classroom"}
    await owner_db.refresh(school)
    assert school.settings["ai_budget"] == {"monthly_usd": 5}  # platform keys untouched
    me = (await client.get("/api/v1/me")).json()
    assert me["school"]["appearance"] == {"accent": "bordeaux", "photo": "classroom"}

    await login(other_client, student.email)
    memberships = (await other_client.get("/api/v1/me")).json()["memberships"]
    assert memberships[0]["appearance"] == {"accent": "bordeaux", "photo": "classroom"}

    teacher = await _teacher(owner_db, school, (cls,), ())
    await login(other_client, teacher.email)
    assert (await other_client.get("/api/v1/me")).json()["school"]["appearance"]["accent"] == (
        "bordeaux"
    )
    denied = await other_client.patch(
        f"{API}/settings", json={"appearance": {"accent": "sapin", "photo": "desk"}}
    )
    assert denied.status_code == 403


async def test_admin_suspends_then_reactivates_a_learner(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    student = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, cls, student)
    await _admin(client, owner_db, school)
    await login(other_client, student.email)
    assert len((await other_client.get("/api/v1/me/memberships")).json()) == 1

    suspended = await client.post(f"{API}/students/{student.id}/suspend")
    assert suspended.status_code == 200 and suspended.json()["membership_status"] == "suspended"
    assert (await other_client.get("/api/v1/me/memberships")).json() == []  # immediate
    assert (await other_client.get("/api/v1/me")).status_code == 200  # account kept

    back = await client.post(f"{API}/students/{student.id}/reactivate")
    assert back.json()["membership_status"] == "active"
    assert len((await other_client.get("/api/v1/me/memberships")).json()) == 1

    teacher = await _teacher(owner_db, school, (cls,), (TeacherPermission.STUDENTS_CREATE,))
    await login(other_client, teacher.email)
    denied = await other_client.post(f"{API}/students/{student.id}/suspend")
    assert denied.status_code == 403


async def test_code_usage_history(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    await _admin(client, owner_db, school)
    code = await _code(client, cls)
    joined = await other_client.post("/api/v1/auth/join", json={**JOIN, "code": code["code"]})
    assert joined.status_code == 201

    uses = await client.get(f"{API}/invitation-codes/{code['id']}/uses")
    assert uses.status_code == 200
    assert [(u["first_name"], u["last_name"]) for u in uses.json()] == [("Lina", "Mansouri")]

    other = await _school(owner_db, "École B")
    await _admin(other_client, owner_db, other)
    hidden = await other_client.get(f"{API}/invitation-codes/{code['id']}/uses")
    assert hidden.status_code == 404


async def test_email_lookups_share_a_per_row_budget(
    client: AsyncClient, owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each CSV row (and each manual creation) checks whether an e-mail has an account: the
    budget is charged per e-mail, not per file."""
    monkeypatch.setattr(imports, "EMAIL_LOOKUPS_PER_HOUR", 3)
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    await _admin(client, owner_db, school)
    content = (
        b"email,first_name,last_name,class\n"
        b"a@example.com,A,A,Anglais B1\nb@example.com,B,B,Anglais B1\n"
    )
    first = await client.post(f"{API}/imports", files={"file": ("a.csv", content, "text/csv")})
    assert first.status_code == 201
    created = await client.post(f"{API}/students", json=_student_body(cls, "c@example.com"))
    assert created.status_code == 201  # 3rd lookup
    second = await client.post(f"{API}/imports", files={"file": ("b.csv", content, "text/csv")})
    assert second.status_code == 429
    refused = await client.post(f"{API}/students", json=_student_body(cls, "d@example.com"))
    assert refused.status_code == 429


# --- a teacher opens their own class and invites their learners (DEC-084) ----------------------


async def test_teacher_opens_a_class_and_invites_with_a_link(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A", ("en",))
    assigned = await make_class(owner_db, school, "Anglais A2", "en", "A2")
    teacher = await _teacher(owner_db, school, (assigned,))
    await login(client, teacher.email)

    assert (await client.get("/api/v1/teach/languages")).json() == ["en"]
    refused = await client.post(
        "/api/v1/teach/classes",
        json={"name": "Allemand", "language_code": "de", "cefr_level": "A1"},
    )
    assert refused.status_code == 422 and refused.json()["code"] == "language_not_enabled"

    opened = await client.post(
        "/api/v1/teach/classes",
        json={"name": "Anglais B1 du soir", "language_code": "en", "cefr_level": "B1"},
    )
    assert opened.status_code == 201, opened.text
    cls = opened.json()
    assert cls["created_by"] == str(teacher.id)
    assert [t["id"] for t in cls["teachers"]] == [str(teacher.id)]
    mine = [c["id"] for c in (await client.get("/api/v1/teach/classes")).json()]
    assert cls["id"] in mine and str(assigned.id) in mine

    # No delegated permission: codes only for the class they opened, never for the other one.
    own = await owner_db.get(SchoolClass, cls["id"])
    assert own is not None
    code = await _code(client, own)
    assert (await _code_response(client, assigned)).status_code == 403
    listed = await client.get(f"{API}/invitation-codes")
    assert [c["id"] for c in listed.json()["items"]] == [code["id"]]
    deactivated = await client.post(f"{API}/invitation-codes/{code['id']}/deactivate")
    assert deactivated.status_code == 200
    regenerated = await client.post(f"{API}/invitation-codes/{code['id']}/regenerate", json={})
    assert regenerated.status_code == 201
    link_code = regenerated.json()["code"]

    # The learner opens the link (/join?code=…) and signs up into the class.
    joined = await other_client.post("/api/v1/auth/join", json={**JOIN, "code": link_code})
    assert joined.status_code == 201, joined.text
    enrolled = await owner_db.scalar(
        select(ClassEnrollment).where(ClassEnrollment.class_id == own.id)
    )
    assert enrolled is not None

    # The school admin sees the class like any other and keeps control.
    await _admin(other_client, owner_db, school)
    seen = await other_client.get(f"{API}/classes/{cls['id']}")
    assert seen.status_code == 200 and seen.json()["created_by"] == str(teacher.id)


async def test_teacher_class_creation_is_scoped_to_their_school(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school_a = await _school(owner_db, "École A", ("en",))
    school_b = await _school(owner_db, "École B", ("en",))
    foreign = await make_class(owner_db, school_b, "Anglais B1", "en", "B1")
    teacher = await _teacher(owner_db, school_a)
    await login(client, teacher.email)

    opened = await client.post(
        "/api/v1/teach/classes",
        json={
            "name": "Anglais",
            "language_code": "en",
            "cefr_level": "A1",
            "school_id": str(school_b.id),
        },
    )
    assert opened.status_code == 422  # unknown field: the school always comes from the token
    opened = await client.post(
        "/api/v1/teach/classes", json={"name": "Anglais", "language_code": "en", "cefr_level": "A1"}
    )
    created = await owner_db.get(SchoolClass, opened.json()["id"])
    assert created is not None and created.school_id == school_a.id
    # Another school's class: 404 for its codes, whatever the teacher created.
    assert (await _code_response(client, foreign)).status_code == 404
    assert (await client.get(f"{API}/classes/{foreign.id}")).status_code == 404


@pytest.mark.parametrize("role", [UserRole.STUDENT, UserRole.SCHOOL_ADMIN])
async def test_only_teachers_open_classes_from_the_teacher_space(
    client: AsyncClient, owner_db: AsyncSession, role: UserRole
) -> None:
    school = await _school(owner_db, "École A", ("en",))
    user = await make_user(owner_db, role, school=school)
    await login(client, user.email)
    resp = await client.post(
        "/api/v1/teach/classes", json={"name": "X", "language_code": "en", "cefr_level": "A1"}
    )
    assert resp.status_code == 403
