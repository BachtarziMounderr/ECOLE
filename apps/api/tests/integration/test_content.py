"""Content authoring (§9 to §12, REQ-CNT-001 to 011, 015 to 019; RBAC_MATRIX §3).

Every route is checked across schools: another school's ids must answer 404 (IDOR)."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.rls import set_rls_context
from app.modules.content.models import Course
from app.modules.identity.models import User, UserRole
from app.modules.organization.models import (
    ClassTeacher,
    SchoolClass,
    TeacherPermission,
    TeacherPermissionGrant,
)
from app.modules.schools.models import School, SchoolLanguage
from tests.factories import make_class, make_school, make_user
from tests.helpers import login, login_as

API = "/api/v1/content"

MCQ = {
    "usage": "assessment",
    "type": "mcq",
    "skill": "grammar",
    "prompt": {"question": "Past of 'go'?", "options": ["goed", "went", "gone"]},
    "answer_key": {"correct_index": 1},
}


async def _school(db: AsyncSession, name: str) -> School:
    school = await make_school(db, name)
    for code in ("en", "de"):
        db.add(SchoolLanguage(school_id=school.id, language_code=code, is_active=True))
    await db.commit()
    return school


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


async def _course(client: AsyncClient, **extra: Any) -> dict[str, Any]:
    body = {"language_code": "en", "cefr_level": "B1", "title": "Present tenses", **extra}
    resp = await client.post(f"{API}/courses", json=body)
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


async def _publishable_course(client: AsyncClient, **extra: Any) -> dict[str, Any]:
    """A course with one complete lesson, published."""
    course = await _course(client, **extra)
    lesson = (
        await client.post(
            f"{API}/courses/{course['id']}/lessons",
            json={"title": "Simple present", "objective": "Talk about habits"},
        )
    ).json()
    block = await client.post(
        f"{API}/lessons/{lesson['id']}/blocks", json={"kind": "text", "body": {"text": "Hi"}}
    )
    assert block.status_code == 201, block.text
    notion = (
        await client.post(
            f"{API}/notions",
            json={
                "language_code": "en",
                "kind": "grammar_rule",
                "front": "go / went",
                "back": "aller (prétérit irrégulier)",
            },
        )
    ).json()
    exercise = await client.post(
        f"{API}/lessons/{lesson['id']}/exercises", json={**MCQ, "notion_ids": [notion["id"]]}
    )
    assert exercise.status_code == 201, exercise.text
    published = await client.post(f"{API}/exercises/{exercise.json()['id']}/publish")
    assert published.status_code == 200, published.text
    resp = await client.post(f"{API}/courses/{course['id']}/publish")
    assert resp.status_code == 200, resp.text
    return {
        "course": resp.json(),
        "lesson": lesson,
        "block": block.json(),
        "exercise": published.json(),
        "notion": notion,
    }


# --- roles and scopes ---------------------------------------------------------------------


async def test_learners_have_no_authoring_access(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    await login_as(client, owner_db, UserRole.STUDENT, school)
    assert (await client.get(f"{API}/courses")).status_code == 403
    assert (await client.post(f"{API}/courses", json={})).status_code in (403, 422)


async def test_teacher_content_is_personal_by_default(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    author = await _teacher(owner_db, school)
    colleague = await _teacher(owner_db, school)
    admin = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school)

    await login(client, author.email)
    course = await _course(client)
    assert course["scope"] == "class" and course["status"] == "draft" and course["can_edit"]
    forbidden = await client.post(
        f"{API}/courses",
        json={"scope": "school", "language_code": "en", "cefr_level": "A1", "title": "x"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "scope_not_allowed"
    assert (
        await client.post(
            f"{API}/courses",
            json={"scope": "global", "language_code": "en", "cefr_level": "A1", "title": "x"},
        )
    ).status_code == 403

    await login(client, colleague.email)  # REQ-CNT-008: invisible to other teachers
    assert (await client.get(f"{API}/courses/{course['id']}")).status_code == 404
    assert (await client.get(f"{API}/courses")).json()["items"] == []

    await login(client, admin.email)  # REQ-ADM-005: the admin sees and moderates
    seen = await client.get(f"{API}/courses/{course['id']}")
    assert seen.status_code == 200 and seen.json()["can_edit"] is True
    assert seen.json()["owner_name"]


async def test_publish_school_permission_shares_a_course(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    author = await _teacher(
        owner_db, school, permissions=(TeacherPermission.CONTENT_PUBLISH_SCHOOL,)
    )
    colleague = await _teacher(owner_db, school)

    await login(client, author.email)
    data = await _publishable_course(client, scope="school")
    course_id = data["course"]["id"]
    assert data["course"]["scope"] == "school"

    await login(client, colleague.email)  # visible and assignable, not editable
    seen = await client.get(f"{API}/courses/{course_id}")
    assert seen.status_code == 200 and seen.json()["can_edit"] is False
    patch = await client.patch(f"{API}/courses/{course_id}", json={"title": "Mine now"})
    assert patch.status_code == 403
    lesson = await client.patch(f"{API}/lessons/{data['lesson']['id']}", json={"title": "x"})
    assert lesson.status_code == 403


async def test_a_draft_school_course_stays_with_its_author(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    author = await _teacher(
        owner_db, school, permissions=(TeacherPermission.CONTENT_PUBLISH_SCHOOL,)
    )
    colleague = await _teacher(owner_db, school)
    await login(client, author.email)
    course = await _course(client, scope="school")
    await login(client, colleague.email)
    assert (await client.get(f"{API}/courses/{course['id']}")).status_code == 404


# --- authoring flow -----------------------------------------------------------------------


async def test_course_publication_requires_complete_lessons(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    course = await _course(client)

    empty = await client.post(f"{API}/courses/{course['id']}/publish")
    assert empty.status_code == 409 and empty.json()["code"] == "not_publishable"
    assert {e["code"] for e in empty.json()["errors"]} == {"no_lessons"}

    lesson = (
        await client.post(
            f"{API}/courses/{course['id']}/lessons",
            json={"title": "Habits", "objective": "Talk about habits"},
        )
    ).json()
    incomplete = await client.post(f"{API}/courses/{course['id']}/publish")
    assert {e["code"] for e in incomplete.json()["errors"]} == {"no_content", "no_assessment"}

    # A draft exercise does not count (DEC-026); an assessment needs a notion (REQ-CNT-018).
    exercise = (await client.post(f"{API}/lessons/{lesson['id']}/exercises", json=MCQ)).json()
    assert exercise["review_status"] == "draft" and exercise["origin"] == "manual"
    refused = await client.post(f"{API}/exercises/{exercise['id']}/publish")
    assert refused.status_code == 409 and refused.json()["code"] == "notion_required"


async def test_full_authoring_flow(client: AsyncClient, owner_db: AsyncSession) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    data = await _publishable_course(client)
    course = data["course"]
    assert course["status"] == "published" and course["published_at"]
    assert course["lessons"][0]["status"] == "published"
    assert course["lessons"][0]["published_assessment_count"] == 1

    detail = await client.get(f"{API}/lessons/{data['lesson']['id']}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["exercises"][0]["answer_key"] == {"correct_index": 1}
    assert body["exercises"][0]["notions"][0]["front"] == "go / went"

    # The last notion of a published assessment cannot be removed.
    unlinked = await client.put(
        f"{API}/exercises/{data['exercise']['id']}/notions", json={"notion_ids": []}
    )
    assert unlinked.status_code == 409


async def test_markup_never_reaches_the_database(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    course = await _course(client, title="<b>Tenses</b>")
    assert course["title"] == "Tenses"
    lesson = (
        await client.post(
            f"{API}/courses/{course['id']}/lessons", json={"title": "L1", "objective": "O"}
        )
    ).json()
    block = await client.post(
        f"{API}/lessons/{lesson['id']}/blocks",
        json={"kind": "text", "body": {"text": "<script>alert(1)</script>Read **this**"}},
    )
    assert block.status_code == 201
    assert block.json()["body"] == {"text": "Read **this**"}
    only_markup = await client.post(
        f"{API}/lessons/{lesson['id']}/blocks",
        json={"kind": "text", "body": {"text": "<img src=x onerror=alert(1)>"}},
    )
    assert only_markup.status_code == 422


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        ("text", {"text": ""}),
        ("text", {"text": "ok", "html": "<p>"}),
        ("vocabulary_list", {"items": []}),
        ("example", {"translation": "x"}),
        ("audio_tts", {"text": "x" * 1001}),
    ],
)
async def test_invalid_blocks_are_rejected(
    client: AsyncClient, owner_db: AsyncSession, kind: str, body: dict[str, Any]
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    course = await _course(client)
    lesson = (
        await client.post(
            f"{API}/courses/{course['id']}/lessons", json={"title": "L1", "objective": "O"}
        )
    ).json()
    resp = await client.post(
        f"{API}/lessons/{lesson['id']}/blocks", json={"kind": kind, "body": body}
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "invalid_block"


async def test_invalid_exercises_are_rejected_with_field_errors(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    course = await _course(client)
    lesson = (
        await client.post(
            f"{API}/courses/{course['id']}/lessons", json={"title": "L1", "objective": "O"}
        )
    ).json()
    bad = {**MCQ, "answer_key": {"correct_index": 9}}
    resp = await client.post(f"{API}/lessons/{lesson['id']}/exercises", json=bad)
    assert resp.status_code == 422 and resp.json()["code"] == "invalid_exercise"
    assert resp.json()["errors"][0]["field"] == "answer_key"
    placement = {**MCQ, "usage": "placement"}
    assert (
        await client.post(f"{API}/lessons/{lesson['id']}/exercises", json=placement)
    ).status_code == 422


async def test_lessons_and_blocks_keep_their_order(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    course = await _course(client)
    ids = []
    for title in ("One", "Two", "Three"):
        resp = await client.post(
            f"{API}/courses/{course['id']}/lessons", json={"title": title, "objective": "O"}
        )
        ids.append(resp.json()["id"])
    first = await client.post(
        f"{API}/courses/{course['id']}/lessons",
        json={"title": "Zero", "objective": "O", "position": 0},
    )
    ids.insert(0, first.json()["id"])
    titles = [
        lsn["title"]
        for lsn in (await client.get(f"{API}/courses/{course['id']}")).json()["lessons"]
    ]
    assert titles == ["Zero", "One", "Two", "Three"]

    reversed_ids = list(reversed(ids))
    ok = await client.put(f"{API}/courses/{course['id']}/lessons/order", json={"ids": reversed_ids})
    assert ok.status_code == 204
    titles = [
        lsn["title"]
        for lsn in (await client.get(f"{API}/courses/{course['id']}")).json()["lessons"]
    ]
    assert titles == ["Three", "Two", "One", "Zero"]
    partial = await client.put(f"{API}/courses/{course['id']}/lessons/order", json={"ids": ids[:2]})
    assert partial.status_code == 422


async def test_deleting_a_published_item_archives_it(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """REQ-CNT-016: drafts disappear; what learners may have seen is archived."""
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    data = await _publishable_course(client)
    lesson_id, exercise_id = data["lesson"]["id"], data["exercise"]["id"]

    assert (await client.delete(f"{API}/exercises/{exercise_id}")).status_code == 204
    exercises = (await client.get(f"{API}/lessons/{lesson_id}")).json()["exercises"]
    assert exercises[0]["review_status"] == "archived"
    assert (await client.delete(f"{API}/lessons/{lesson_id}")).status_code == 204
    assert (await client.get(f"{API}/lessons/{lesson_id}")).json()["status"] == "archived"

    draft = (
        await client.post(
            f"{API}/courses/{data['course']['id']}/lessons", json={"title": "D", "objective": "O"}
        )
    ).json()
    assert (await client.delete(f"{API}/lessons/{draft['id']}")).status_code == 204
    assert (await client.get(f"{API}/lessons/{draft['id']}")).status_code == 404

    assert (await client.delete(f"{API}/courses/{data['course']['id']}")).status_code == 204
    archived = (await client.get(f"{API}/courses/{data['course']['id']}")).json()
    assert archived["status"] == "archived"
    blocked = await client.post(
        f"{API}/courses/{data['course']['id']}/lessons", json={"title": "x", "objective": "y"}
    )
    assert blocked.status_code == 409


async def test_notions_are_deduplicated_per_school(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    teacher_a = await _teacher(owner_db, school_a)
    teacher_b = await _teacher(owner_db, school_b)
    body = {"language_code": "de", "kind": "vocabulary", "front": "der Hund", "back": "le chien"}

    await login(client, teacher_a.email)
    first = await client.post(f"{API}/notions", json=body)
    assert first.status_code == 201 and first.json()["scope"] == "school"
    again = await client.post(f"{API}/notions", json={**body, "front": "  Der   HUND. "})
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert (await client.get(f"{API}/notions", params={"q": "hund"})).json()["items"]

    await login(client, teacher_b.email)
    assert (await client.get(f"{API}/notions", params={"q": "hund"})).json()["items"] == []
    other = await client.post(f"{API}/notions", json=body)
    assert other.status_code == 201 and other.json()["id"] != first.json()["id"]

    # A notion of another school cannot be attached to an exercise.
    course = await _course(client, language_code="de")
    lesson = (
        await client.post(
            f"{API}/courses/{course['id']}/lessons", json={"title": "L", "objective": "O"}
        )
    ).json()
    resp = await client.post(
        f"{API}/lessons/{lesson['id']}/exercises",
        json={**MCQ, "notion_ids": [first.json()["id"]]},
    )
    assert resp.status_code == 422 and resp.json()["code"] == "unknown_notion"


# --- assignments --------------------------------------------------------------------------


async def test_assignments_follow_the_teachers_classes(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    mine = await make_class(owner_db, school, "Anglais B1")
    german = await make_class(owner_db, school, "Allemand A1", language="de", level="A1")
    theirs = await make_class(owner_db, school, "Anglais B2", level="B2")
    teacher = await _teacher(owner_db, school, classes=(mine, german))
    await _teacher(owner_db, school, classes=(theirs,))
    admin = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school)

    await login(client, teacher.email)
    course = await _course(client)
    url = f"{API}/courses/{course['id']}/assignments"
    created = await client.post(url, json={"class_id": str(mine.id)})
    assert created.status_code == 201 and created.json()["class_name"] == "Anglais B1"
    assert (await client.post(url, json={"class_id": str(mine.id)})).json()[
        "code"
    ] == "already_assigned"
    assert (await client.post(url, json={"class_id": str(theirs.id)})).status_code == 404
    mismatch = await client.post(url, json={"class_id": str(german.id)})
    assert mismatch.status_code == 409 and mismatch.json()["code"] == "language_mismatch"
    assert len((await client.get(url)).json()) == 1

    # Even the admin cannot send a teacher's personal course to someone else's class.
    await login(client, admin.email)
    owner_only = await client.post(url, json={"class_id": str(theirs.id)})
    assert owner_only.status_code == 403 and owner_only.json()["code"] == "class_course_owner_only"

    await login(client, teacher.email)
    assert (await client.delete(f"{API}/assignments/{created.json()['id']}")).status_code == 204
    assert (await client.get(url)).json() == []


async def test_scope_downgrade_is_refused_while_shared(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    theirs = await make_class(owner_db, school)
    author = await _teacher(
        owner_db, school, permissions=(TeacherPermission.CONTENT_PUBLISH_SCHOOL,)
    )
    colleague = await _teacher(owner_db, school, classes=(theirs,))
    await login(client, author.email)
    data = await _publishable_course(client, scope="school")
    course_id = data["course"]["id"]
    await login(client, colleague.email)
    assigned = await client.post(
        f"{API}/courses/{course_id}/assignments", json={"class_id": str(theirs.id)}
    )
    assert assigned.status_code == 201
    await login(client, author.email)
    resp = await client.patch(f"{API}/courses/{course_id}", json={"scope": "class"})
    assert resp.status_code == 409 and resp.json()["code"] == "course_assigned_elsewhere"


# --- global library -----------------------------------------------------------------------


async def test_global_library_is_granted_per_school(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    admin_a = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_a)
    admin_b = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_b)
    teacher_a = await _teacher(owner_db, school_a)

    await login_as(other_client, owner_db, UserRole.SUPER_ADMIN)
    data = await _publishable_course(other_client)
    course_id = data["course"]["id"]
    assert data["course"]["scope"] == "global" and data["course"]["school_id"] is None

    await login(client, admin_a.email)
    assert (await client.get(f"{API}/courses/{course_id}")).status_code == 404  # not granted

    library = f"/api/v1/platform/schools/{school_a.id}/library"
    granted = await other_client.put(library, json={"course_ids": [course_id]})
    assert granted.status_code == 200 and granted.json()[0]["granted"] is True
    not_global = await other_client.put(library, json={"course_ids": [str(uuid.uuid4())]})
    assert not_global.status_code == 422

    seen = await client.get(f"{API}/courses/{course_id}")
    assert seen.status_code == 200 and seen.json()["can_edit"] is False
    assert (await client.get(f"{API}/lessons/{data['lesson']['id']}")).status_code == 200
    assert (
        await client.patch(f"{API}/lessons/{data['lesson']['id']}", json={"title": "x"})
    ).status_code == 403
    assert (await client.get(library)).status_code == 403  # super-admin only

    # REQ-CNT-005: « Dupliquer pour mon école »; the original is untouched.
    copy = await client.post(f"{API}/courses/{course_id}/copy-to-school")
    assert copy.status_code == 201, copy.text
    copied = copy.json()
    assert copied["source_course_id"] == course_id and copied["scope"] == "school"
    assert copied["status"] == "draft" and copied["can_edit"] is True
    assert copied["lessons"][0]["published_assessment_count"] == 1
    renamed = await client.patch(f"{API}/courses/{copied['id']}", json={"title": "Our version"})
    assert renamed.status_code == 200
    assert (await other_client.get(f"{API}/courses/{course_id}")).json()[
        "title"
    ] == "Present tenses"

    await login(client, teacher_a.email)  # without content.publish_school: a personal copy
    teacher_copy = await client.post(f"{API}/courses/{course_id}/copy-to-school")
    assert teacher_copy.status_code == 201 and teacher_copy.json()["scope"] == "class"

    await login(client, admin_b.email)
    assert (await client.get(f"{API}/courses/{course_id}")).status_code == 404
    assert (await client.post(f"{API}/courses/{course_id}/copy-to-school")).status_code == 404
    assert (await client.get(f"{API}/courses/{copied['id']}")).status_code == 404

    # The super-admin never sees school content.
    assert (await other_client.get(f"{API}/courses/{copied['id']}")).status_code == 404


# --- cross-school isolation ---------------------------------------------------------------


async def test_another_schools_content_is_unreachable_by_id(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """IDOR: every content route answers 404 to the staff of another school."""
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    class_a = await make_class(owner_db, school_a)
    class_b = await make_class(owner_db, school_b)
    teacher_a = await _teacher(owner_db, school_a, classes=(class_a,))
    admin_b = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_b)
    teacher_b = await _teacher(
        owner_db,
        school_b,
        classes=(class_b,),
        permissions=(TeacherPermission.CONTENT_PUBLISH_SCHOOL,),
    )

    await login(client, teacher_a.email)
    data = await _publishable_course(client)
    course_id, lesson_id = data["course"]["id"], data["lesson"]["id"]
    block_id, exercise_id = data["block"]["id"], data["exercise"]["id"]
    assignment = await client.post(
        f"{API}/courses/{course_id}/assignments", json={"class_id": str(class_a.id)}
    )
    assignment_id = assignment.json()["id"]

    calls: list[tuple[str, str, dict[str, Any] | None]] = [
        ("GET", f"/courses/{course_id}", None),
        ("PATCH", f"/courses/{course_id}", {"title": "x"}),
        ("DELETE", f"/courses/{course_id}", None),
        ("POST", f"/courses/{course_id}/publish", None),
        ("POST", f"/courses/{course_id}/copy-to-school", None),
        ("GET", f"/courses/{course_id}/assignments", None),
        ("POST", f"/courses/{course_id}/assignments", {"class_id": str(class_b.id)}),
        ("DELETE", f"/assignments/{assignment_id}", None),
        ("POST", f"/courses/{course_id}/lessons", {"title": "x", "objective": "y"}),
        ("PUT", f"/courses/{course_id}/lessons/order", {"ids": [lesson_id]}),
        ("GET", f"/lessons/{lesson_id}", None),
        ("PATCH", f"/lessons/{lesson_id}", {"title": "x"}),
        ("DELETE", f"/lessons/{lesson_id}", None),
        ("POST", f"/lessons/{lesson_id}/blocks", {"kind": "text", "body": {"text": "x"}}),
        ("PUT", f"/lessons/{lesson_id}/blocks/order", {"ids": [block_id]}),
        ("PATCH", f"/blocks/{block_id}", {"body": {"text": "x"}}),
        ("DELETE", f"/blocks/{block_id}", None),
        ("POST", f"/lessons/{lesson_id}/exercises", MCQ),
        ("POST", f"/lessons/{lesson_id}/exercises/publish", {"exercise_ids": [exercise_id]}),
        ("PATCH", f"/exercises/{exercise_id}", {"points": 3}),
        ("DELETE", f"/exercises/{exercise_id}", None),
        ("POST", f"/exercises/{exercise_id}/publish", None),
        ("PUT", f"/exercises/{exercise_id}/notions", {"notion_ids": []}),
    ]
    for user in (admin_b, teacher_b):
        await login(client, user.email)
        for method, path, body in calls:
            resp = await client.request(method, f"{API}{path}", json=body)
            assert resp.status_code == 404, (user.role, method, path, resp.status_code)
        assert (await client.get(f"{API}/courses")).json()["items"] == []

    await login(client, teacher_a.email)  # nothing changed
    course = (await client.get(f"{API}/courses/{course_id}")).json()
    assert course["status"] == "published" and course["title"] == "Present tenses"


async def test_rls_isolates_content_without_the_service_checks(
    app_engine: AsyncEngine, client: AsyncClient, owner_db: AsyncSession
) -> None:
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    teacher_a = await _teacher(owner_db, school_a)
    admin_b = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_b)
    await login(client, teacher_a.email)
    data = await _publishable_course(client)

    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, role="school_admin", user_id=admin_b.id, school_id=school_b.id)
        assert (await s.execute(select(Course))).all() == []
        for table in ("lessons", "lesson_blocks", "exercises", "exercise_notions", "notions"):
            count = await s.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
            assert count == 0, table
        updated = await s.execute(
            text("UPDATE courses SET title = 'pwned' WHERE id = :id"),
            {"id": data["course"]["id"]},
        )
        assert updated.rowcount == 0  # type: ignore[attr-defined]

    async with AsyncSession(app_engine) as s, s.begin():  # a learner without enrolment sees nothing
        await set_rls_context(
            s, role="student", user_id=uuid.uuid4(), student_school_ids=(school_a.id,)
        )
        assert (await s.execute(select(Course))).all() == []


async def test_anonymous_sessions_read_no_library_notion(
    app_engine: AsyncEngine, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(other_client, owner_db, UserRole.SUPER_ADMIN)
    await _publishable_course(other_client)
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, role="anonymous")
        for table in ("notions", "exercise_notions", "courses", "exercises"):
            count = await s.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
            assert count == 0, table
