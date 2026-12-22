"""What learners see of the content (REQ-CNT-007, REQ-CNT-015, REQ-CNT-021; DEC-008, DEC-067).

A course reaches a learner only once published and assigned to a class (or group) where they
are actively enrolled. Everything else answers 404, whatever id is tried."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.ids import uuid7
from app.core.rls import set_rls_context
from app.modules.content.documents import extract_document_text
from app.modules.content.models import Course
from app.modules.identity.models import UserRole
from app.modules.organization.models import (
    ClassEnrollment,
    ClassGroup,
    EnrollmentStatus,
    GroupMember,
    MembershipStatus,
    SchoolMembership,
)
from tests.factories import enroll, make_class, make_user
from tests.helpers import login
from tests.integration.test_content import MCQ, _publishable_course, _school, _teacher
from tests.pdfs import make_pdf

API = "/api/v1/content"
LEARN = "/api/v1/learning"


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: str) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)


async def _setup(client: AsyncClient, owner_db: AsyncSession) -> dict[str, Any]:
    """École A: a teacher's published course assigned to class B1, one enrolled learner."""
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    teacher = await _teacher(owner_db, school, (cls,))
    learner = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, cls, learner)
    await login(client, teacher.email)
    data = await _publishable_course(client)
    assigned = await client.post(
        f"{API}/courses/{data['course']['id']}/assignments", json={"class_id": str(cls.id)}
    )
    assert assigned.status_code == 201, assigned.text
    return {**data, "school": school, "class": cls, "teacher": teacher, "learner": learner}


async def test_an_enrolled_learner_reads_the_assigned_course(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    course_id, lesson_id = s["course"]["id"], s["lesson"]["id"]
    await login(client, s["learner"].email)

    courses = (await client.get(f"{LEARN}/courses")).json()
    assert [(c["id"], c["school_name"], c["lesson_count"]) for c in courses] == [
        (course_id, "École A", 1)
    ]
    # « Mes cours »: the course names the learner's class it is followed in.
    assert courses[0]["class_ids"] == [str(s["class"].id)]
    course = (await client.get(f"{LEARN}/courses/{course_id}")).json()
    assert [
        (item["id"], item["unlocked"], item["exercise_count"]) for item in course["lessons"]
    ] == [(lesson_id, True, 1)]
    lesson = (await client.get(f"{LEARN}/lessons/{lesson_id}")).json()
    assert [b["body"] for b in lesson["blocks"]] == [{"text": "Hi"}]
    # The only exercise is an assessment one: it is not served before the assessment.
    assert lesson["exercises"] == []
    assert lesson["assessment"] == {
        "mode": "assessment",
        "exercise_count": 1,
        "pass_threshold": 70.0,
    }
    assert lesson["progress"] == {
        "status": "available",
        "best_score": None,
        "last_score": None,
        "attempts": 0,
    }
    assert "correct_index" not in str(lesson)
    assert lesson["next_lesson_id"] is None

    # Learner pages are for learners only.
    await login(client, s["teacher"].email)
    assert (await client.get(f"{LEARN}/courses")).status_code == 403


async def test_drafts_and_unassigned_content_stay_hidden(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    course_id, lesson_id = s["course"]["id"], s["lesson"]["id"]
    # Draft additions to the published course: a lesson and an exercise.
    draft_lesson = (
        await client.post(
            f"{API}/courses/{course_id}/lessons", json={"title": "Draft", "objective": "Later"}
        )
    ).json()
    draft_exercise = await client.post(f"{API}/lessons/{lesson_id}/exercises", json=MCQ)
    assert draft_exercise.status_code == 201
    # Another published course of the teacher, never assigned.
    other = await _publishable_course(client)

    await login(client, s["learner"].email)
    assert [c["id"] for c in (await client.get(f"{LEARN}/courses")).json()] == [course_id]
    course = (await client.get(f"{LEARN}/courses/{course_id}")).json()
    assert [item["id"] for item in course["lessons"]] == [lesson_id]
    lesson = (await client.get(f"{LEARN}/lessons/{lesson_id}")).json()
    assert lesson["assessment"]["exercise_count"] == 1  # the draft does not count
    for url in (
        f"{LEARN}/lessons/{draft_lesson['id']}",
        f"{LEARN}/courses/{other['course']['id']}",
        f"{LEARN}/lessons/{other['lesson']['id']}",
        f"{LEARN}/courses/{uuid.uuid4()}",
    ):
        assert (await client.get(url)).status_code == 404, url

    # Archiving the course takes it away from the learner.
    await login(client, s["teacher"].email)
    assert (await client.delete(f"{API}/courses/{course_id}")).status_code == 204
    await login(client, s["learner"].email)
    assert (await client.get(f"{LEARN}/courses")).json() == []
    assert (await client.get(f"{LEARN}/lessons/{lesson_id}")).status_code == 404


async def test_other_learners_get_404_even_with_the_ids(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    same_school = await make_user(owner_db, UserRole.STUDENT, school=s["school"])
    other_class = await make_class(owner_db, s["school"], "Anglais A2", level="A2")
    await enroll(owner_db, other_class, same_school)
    school_b = await _school(owner_db, "École B")
    class_b = await make_class(owner_db, school_b)
    other_school = await make_user(owner_db, UserRole.STUDENT, school=school_b)
    await enroll(owner_db, class_b, other_school)

    for learner in (same_school, other_school):
        await login(other_client, learner.email)
        assert (await other_client.get(f"{LEARN}/courses")).json() == []
        for url in (
            f"{LEARN}/courses/{s['course']['id']}",
            f"{LEARN}/lessons/{s['lesson']['id']}",
        ):
            assert (await other_client.get(url)).status_code == 404, url


async def test_a_group_assignment_reaches_only_its_members(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    group = ClassGroup(id=uuid7(), school_id=school.id, class_id=cls.id, name="Groupe 1")
    owner_db.add(group)
    await owner_db.commit()
    teacher = await _teacher(owner_db, school, (cls,))
    member = await make_user(owner_db, UserRole.STUDENT, school=school)
    outsider = await make_user(owner_db, UserRole.STUDENT, school=school)
    for learner in (member, outsider):
        await enroll(owner_db, cls, learner)
    owner_db.add(GroupMember(school_id=school.id, group_id=group.id, user_id=member.id))
    await owner_db.commit()

    await login(client, teacher.email)
    data = await _publishable_course(client)
    resp = await client.post(
        f"{API}/courses/{data['course']['id']}/assignments",
        json={"class_id": str(cls.id), "group_id": str(group.id)},
    )
    assert resp.status_code == 201, resp.text

    await login(client, member.email)
    assert len((await client.get(f"{LEARN}/courses")).json()) == 1
    await login(client, outsider.email)
    assert (await client.get(f"{LEARN}/courses")).json() == []
    assert (await client.get(f"{LEARN}/lessons/{data['lesson']['id']}")).status_code == 404


@pytest.mark.parametrize("leaves", ["class", "school"])
async def test_leaving_removes_access(
    client: AsyncClient, owner_db: AsyncSession, leaves: str
) -> None:
    s = await _setup(client, owner_db)
    learner = s["learner"]
    if leaves == "class":
        await owner_db.execute(
            update(ClassEnrollment)
            .where(ClassEnrollment.user_id == learner.id)
            .values(status=EnrollmentStatus.LEFT)
        )
    else:  # DEC-008: the account stays, the school's content goes.
        await owner_db.execute(
            update(SchoolMembership)
            .where(SchoolMembership.user_id == learner.id)
            .values(status=MembershipStatus.LEFT)
        )
    await owner_db.commit()
    await login(client, learner.email)
    assert (await client.get(f"{LEARN}/courses")).json() == []
    assert (await client.get(f"{LEARN}/lessons/{s['lesson']['id']}")).status_code == 404


async def test_sequential_courses_open_one_lesson_at_a_time(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    course_id = s["course"]["id"]
    second = (
        await client.post(
            f"{API}/courses/{course_id}/lessons", json={"title": "Past", "objective": "Tell"}
        )
    ).json()
    await client.post(
        f"{API}/lessons/{second['id']}/blocks", json={"kind": "text", "body": {"text": "Yo"}}
    )
    ex = (
        await client.post(
            f"{API}/lessons/{second['id']}/exercises",
            json={**MCQ, "notion_ids": [s["notion"]["id"]]},
        )
    ).json()
    await client.post(f"{API}/exercises/{ex['id']}/publish")
    assert (await client.post(f"{API}/courses/{course_id}/publish")).status_code == 200

    await login(client, s["learner"].email)
    course = (await client.get(f"{LEARN}/courses/{course_id}")).json()
    assert [item["unlocked"] for item in course["lessons"]] == [True, False]
    first = (await client.get(f"{LEARN}/lessons/{s['lesson']['id']}")).json()
    assert first["next_lesson_id"] == second["id"]
    locked = await client.get(f"{LEARN}/lessons/{second['id']}")
    assert locked.status_code == 423 and locked.json()["code"] == "lesson_locked"

    await login(client, s["teacher"].email)
    patched = await client.patch(f"{API}/courses/{course_id}", json={"sequential_unlock": False})
    assert patched.status_code == 200, patched.text
    await login(client, s["learner"].email)
    assert (await client.get(f"{LEARN}/lessons/{second['id']}")).status_code == 200


async def test_a_pdf_is_reachable_only_through_an_open_lesson(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    upload = await client.post(
        f"{API}/documents",
        files={
            "file": (
                "unit.pdf",
                make_pdf(["Shopping at the market, prices and quantities."]),
                "application/pdf",
            )
        },
    )
    doc = upload.json()
    assert await extract_document_text({}, doc["id"]) == "done"
    unused = (
        await client.post(
            f"{API}/documents",
            files={
                "file": (
                    "other.pdf",
                    make_pdf(["Another document, never shown to learners."]),
                    "application/pdf",
                )
            },
        )
    ).json()
    block = await client.post(
        f"{API}/lessons/{s['lesson']['id']}/blocks",
        json={"kind": "document", "body": {"document_id": doc["id"]}},
    )
    assert block.status_code == 201, block.text

    await login(client, s["learner"].email)
    lesson = (await client.get(f"{LEARN}/lessons/{s['lesson']['id']}")).json()
    assert [(d["id"], d["original_filename"]) for d in lesson["documents"]] == [
        (doc["id"], "unit.pdf")
    ]
    resp = await client.get(f"{LEARN}/documents/{doc['id']}/download-url")
    assert resp.status_code == 200 and resp.json()["url"]
    assert (await client.get(f"{LEARN}/documents/{unused['id']}/download-url")).status_code == 404
    assert (await client.get(f"{API}/documents/{doc['id']}")).status_code == 403  # authoring API

    stranger = await make_user(owner_db, UserRole.STUDENT, school=s["school"])
    await login(other_client, stranger.email)
    assert (
        await other_client.get(f"{LEARN}/documents/{doc['id']}/download-url")
    ).status_code == 404


async def test_rls_alone_limits_a_learner_to_their_published_content(
    app_engine: AsyncEngine, client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    await client.post(f"{API}/lessons/{s['lesson']['id']}/exercises", json=MCQ)  # a draft
    await _publishable_course(client)  # published, never assigned
    stranger = await make_user(owner_db, UserRole.STUDENT, school=s["school"])

    async with AsyncSession(app_engine) as db, db.begin():
        await set_rls_context(
            db, role="student", user_id=s["learner"].id, student_school_ids=(s["school"].id,)
        )
        assert [c.id for c in (await db.scalars(select(Course))).all()] == [
            uuid.UUID(s["course"]["id"])
        ]
        assert await db.scalar(text("SELECT count(*) FROM lessons")) == 1
        assert await db.scalar(text("SELECT count(*) FROM exercises")) == 1  # not the draft
        assert await db.scalar(text("SELECT count(*) FROM course_assignments")) == 1

    async with AsyncSession(app_engine) as db, db.begin():
        await set_rls_context(
            db, role="student", user_id=stranger.id, student_school_ids=(s["school"].id,)
        )
        for table in ("courses", "lessons", "lesson_blocks", "exercises", "course_assignments"):
            count = await db.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
            assert count == 0, table

    async with AsyncSession(app_engine) as db, db.begin():  # membership not active in context
        await set_rls_context(db, role="student", user_id=s["learner"].id, student_school_ids=())
        assert await db.scalar(text("SELECT count(*) FROM courses")) == 0
