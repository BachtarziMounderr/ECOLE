"""Teacher and school follow-up (Phase 12, §30, §40): Parcours 1 data of the teacher's own
classes only, never conversations (DEC-007); isolation (IDOR + RLS on the follow functions)."""

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.core.rls import set_rls_context
from app.modules.identity.models import UserRole
from app.modules.learning.models import LearnerLanguage, LevelSource
from app.seeds.situations import ensure_situations
from tests.factories import make_class, make_school, make_user
from tests.helpers import login
from tests.integration.test_communication import COM, _say, _start
from tests.integration.test_content import _teacher
from tests.integration.test_learning_practice import LEARN, _good, _setup

TEACH = "/api/v1/teach"
SCHOOL = "/api/v1/school"


@pytest.fixture(autouse=True)
async def _situations(owner_db: AsyncSession) -> AsyncIterator[None]:
    await ensure_situations(owner_db)
    await owner_db.commit()
    yield


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: Any) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)
    monkeypatch.setattr("app.modules.communication.router.enqueue", fake_enqueue)


async def _pass(client: AsyncClient, lesson_id: str) -> None:
    attempt = (await client.post(f"{LEARN}/lessons/{lesson_id}/assessment")).json()
    answers = [{"exercise_id": e["id"], "answer": _good(e)} for e in attempt["exercises"]]
    done = await client.post(
        f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit", json={"answers": answers}
    )
    assert done.status_code == 200, done.text


async def _reviews_of(client: AsyncClient, class_id: str, student_id: str) -> int:
    follow = (await client.get(f"{TEACH}/classes/{class_id}/follow")).json()
    row = next(s for s in follow["students"] if s["id"] == student_id)
    return int(row["reviews_done_30d"])


async def test_teacher_follows_parcours_1_of_their_class_only(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    learner = s["learner"]
    owner_db.add(
        LearnerLanguage(
            id=uuid7(),
            user_id=learner.id,
            language_code="en",
            level="B1",
            level_source=LevelSource.SCHOOL,
        )
    )
    await owner_db.commit()
    fill = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    for _ in range(2):  # two failed answers on "go / went"
        assert (await client.post(fill, json={"answer": {"answers": ["walk"]}})).status_code == 200
    await _pass(client, s["lessons"][0])
    cid, sid = str(s["class"].id), str(learner.id)

    await login(other_client, s["teacher"].email)
    follow = await other_client.get(f"{TEACH}/classes/{cid}/follow")
    assert follow.status_code == 200, follow.text
    body = follow.json()
    [row] = body["students"]
    assert row["id"] == sid and row["lessons_validated"] == 1 and row["avg_score"] == 100.0
    assert row["level"] == "B1" and row["last_activity_at"] is not None
    assert [lesson["title"] for lesson in body["lessons"]] == ["Past simple 1", "Past simple 2"]
    assert body["lessons"][0]["validated_pct"] == 100.0
    assert body["frequent_errors"][0]["front"] == "go / went"
    assert body["frequent_errors"][0]["occurrences"] == 2
    assert body["activity"][-1]["active_students"] == 1
    reviews_before = await _reviews_of(other_client, cid, sid)
    assert reviews_before > 0

    # Parcours 2: a conversation reusing the class notion, with errors. None of it reaches
    # the teacher (DEC-007): no new review, no conversation error, no history entry.
    conv = await _start(client, "weekend-story")
    assert (await _say(client, conv["id"], "Yesterday I went to the market.")).status_code == 200
    assert (
        await _say(client, conv["id"], "Yesterday I go to the market and I buyed apples.")
    ).status_code == 200
    assert (await client.post(f"{COM}/conversations/{conv['id']}/end")).status_code == 200
    assert await _reviews_of(other_client, cid, sid) == reviews_before
    again = (await other_client.get(f"{TEACH}/classes/{cid}/follow")).json()
    fronts = {n["front"] for n in again["frequent_errors"] + again["difficult_notions"]}
    assert fronts <= {"go / went", "word order"}

    detail = await other_client.get(f"{TEACH}/classes/{cid}/students/{sid}/follow")
    assert detail.status_code == 200, detail.text
    d = detail.json()
    assert d["lessons"][0]["status"] == "validated" and d["timeline"][0]["score"] == 100.0
    assert {h["type"] for h in d["history"]} <= {
        "assessment",
        "lesson_validated",
        "reviews",
        "level",
    }
    assert "conversation" not in detail.text.lower()

    dashboard = (await other_client.get(f"{TEACH}/dashboard")).json()
    assert [c["id"] for c in dashboard["classes"]] == [cid]
    assert dashboard["classes"][0]["students"] == 1


async def test_follow_isolation(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession, app_engine: Any
) -> None:
    s = await _setup(client, owner_db)
    cid, sid = s["class"].id, s["learner"].id
    await _pass(client, s["lessons"][0])

    # Another teacher of the same school, not assigned to the class.
    other_class = await make_class(owner_db, s["school"], name="Autre classe")
    colleague = await _teacher(owner_db, s["school"], (other_class,))
    await login(other_client, colleague.email)
    assert (await other_client.get(f"{TEACH}/classes/{cid}/follow")).status_code == 404
    assert (
        await other_client.get(f"{TEACH}/classes/{cid}/students/{sid}/follow")
    ).status_code == 404
    assert (await other_client.get(f"{TEACH}/dashboard")).json()["alerts"] == []

    # The class's teacher, asking for a student who is not in the class.
    stranger = await make_user(owner_db, UserRole.STUDENT, school=s["school"])
    await login(other_client, s["teacher"].email)
    assert (
        await other_client.get(f"{TEACH}/classes/{cid}/students/{stranger.id}/follow")
    ).status_code == 404

    # Another school's administrator: 404; the school's own administrator sees it.
    elsewhere = await make_school(owner_db)
    admin_b = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=elsewhere)
    await login(other_client, admin_b.email)
    assert (await other_client.get(f"{SCHOOL}/classes/{cid}/follow")).status_code == 404
    admin_a = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=s["school"])
    await login(other_client, admin_a.email)
    seen = await other_client.get(f"{SCHOOL}/classes/{cid}/follow")
    assert seen.status_code == 200 and len(seen.json()["students"]) == 1
    overview = (await other_client.get(f"{SCHOOL}/follow")).json()
    assert {c["id"] for c in overview["classes"]} >= {str(cid)}

    # Students never reach the follow-up.
    assert (await client.get(f"{TEACH}/classes/{cid}/follow")).status_code == 403

    # RLS: the functions return nothing outside the caller's scope, and the personal tables
    # stay closed to staff.
    for role, uid, school in (
        ("teacher", colleague.id, s["school"].id),
        ("school_admin", admin_b.id, elsewhere.id),
    ):
        async with AsyncSession(app_engine) as session, session.begin():
            await set_rls_context(session, role=role, user_id=uid, school_id=school)
            for fn in ("follow_class_students", "follow_lesson_progress", "follow_notion_states"):
                count = await session.scalar(
                    text(f"SELECT count(*) FROM {fn}(:c)"),  # noqa: S608
                    {"c": cid},
                )
                assert count == 0, (role, fn)
            for table in ("lesson_progress", "assessment_attempts", "review_events"):
                count = await session.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
                assert count == 0, (role, table)
    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(
            session, role="teacher", user_id=s["teacher"].id, school_id=s["school"].id
        )
        mine = await session.scalar(
            text("SELECT count(*) FROM follow_lesson_progress(:c)"), {"c": cid}
        )
        assert mine == 1
    assert uuid.UUID(str(sid))
