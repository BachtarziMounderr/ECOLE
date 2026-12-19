"""Teacher and school follow-up (Phase 12, §30, §40): Parcours 1 data of the teacher's own
classes only, never conversations (DEC-007); isolation (IDOR + RLS on the follow functions)."""

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.core.rls import set_rls_context
from app.domain.leveling import Direction
from app.modules.identity.models import UserRole
from app.modules.learning.models import LearnerLanguage, LevelSource
from app.modules.memory.models import LearningPath
from app.modules.progress.models import (
    LevelChange,
    LevelChangeReason,
    LevelProposal,
    ProposalOutcome,
    ProposalStatus,
)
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


async def _notion_view(client: AsyncClient, class_id: str, student_id: str) -> Any:
    follow = (await client.get(f"{TEACH}/classes/{class_id}/follow")).json()
    detail = (await client.get(f"{TEACH}/classes/{class_id}/students/{student_id}/follow")).json()
    row = next(s for s in follow["students"] if s["id"] == student_id)
    return (
        follow["difficult_notions"],
        follow["notions_to_review"],
        detail["notions_to_review"],
        row["due_reviews"],
    )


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
    notions_before = await _notion_view(other_client, cid, sid)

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
    # The SRS state staff see is replayed from Parcours 1 events only: a class notion failed in
    # the conversation changes the learner's own memory, not the teacher's view (DEC-075).
    assert await _notion_view(other_client, cid, sid) == notions_before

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
            for fn in ("follow_class_students", "follow_lesson_progress", "follow_notion_events"):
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


async def test_level_reached_through_conversations_stays_private(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    """A level accepted from a Parcours 2 proposal is the learner's own business: the teacher
    keeps seeing the level held before it; a Parcours 1 change is shown (DEC-007, DEC-075)."""
    s = await _setup(client, owner_db)
    learner = s["learner"]
    language = LearnerLanguage(
        id=uuid7(),
        user_id=learner.id,
        language_code="en",
        level="B1",
        level_source=LevelSource.SCHOOL,
    )
    owner_db.add(language)
    await owner_db.commit()
    cid, sid = str(s["class"].id), str(learner.id)
    await login(other_client, s["teacher"].email)

    async def seen_level() -> str | None:
        follow = (await other_client.get(f"{TEACH}/classes/{cid}/follow")).json()
        return next(r["level"] for r in follow["students"] if r["id"] == sid)

    async def change(path: LearningPath, src: str, dst: str, days_ago: int) -> None:
        at = utcnow() - timedelta(days=days_ago)
        proposal = LevelProposal(
            id=uuid7(),
            user_id=learner.id,
            language_code="en",
            path=path,
            direction=Direction.UP,
            from_level=src,
            to_level=dst,
            window_avg=95.0,
            window_size=3,
            status=ProposalStatus.ACCEPTED,
            outcome=ProposalOutcome.LEVEL_UP,
            created_at=at,
            decided_at=at,
        )
        owner_db.add(proposal)
        await owner_db.flush()
        owner_db.add(
            LevelChange(
                id=uuid7(),
                user_id=learner.id,
                language_code="en",
                from_level=src,
                to_level=dst,
                reason=LevelChangeReason.PROPOSAL_UP,
                proposal_id=proposal.id,
                changed_at=at,
            )
        )
        language.level, language.level_source = dst, LevelSource.LEVEL_CHANGE
        await owner_db.commit()

    await change(LearningPath.COMMUNICATION, "B1", "B2", days_ago=3)
    assert await seen_level() == "B1"
    await change(LearningPath.SCHOOL, "B2", "C1", days_ago=1)
    assert await seen_level() == "C1"


async def test_free_answers_with_full_ai_marks_are_shown_for_re_reading(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession, app_engine: Any
) -> None:
    """KI-022 (DEC-079): the teacher sees the free answers the AI gave full marks."""
    s = await _setup(client, owner_db)
    url = f"{LEARN}/exercises/{s['ids']['free']}/answer"
    full = "Last weekend i visited my grandmother and we cooked."
    assert (await client.post(url, json={"answer": {"text": full}})).json()["score"] == 1.0
    assert (await client.post(url, json={"answer": {"text": "Fine."}})).json()["score"] < 1
    await login(other_client, s["teacher"].email)
    body = (await other_client.get(f"{TEACH}/classes/{s['class'].id}/follow")).json()
    [mark] = body["ai_full_marks"]
    assert mark["answer"] == full and mark["student_id"] == str(s["learner"].id)
    assert mark["question"] == "Racontez votre week-end." and mark["in_assessment"] is False
    # Another school's teacher reaches nothing; the function alone returns nothing either.
    elsewhere = await make_school(owner_db)
    stranger = await make_user(owner_db, UserRole.TEACHER, school=elsewhere)
    await login(other_client, stranger.email)
    assert (await other_client.get(f"{TEACH}/classes/{s['class'].id}/follow")).status_code == 404
    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(session, role="teacher", user_id=stranger.id, school_id=elsewhere.id)
        count = await session.scalar(
            text("SELECT count(*) FROM follow_ai_full_marks(:c, now() - interval '1 day')"),
            {"c": s["class"].id},
        )
        assert count == 0


async def test_dashboard_reuses_class_figures_but_checks_access_each_time(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    """KI-030: the class aggregates are cached a minute; the list of classes is not."""
    from app.core.redis import get_redis

    s = await _setup(client, owner_db)
    cid = s["class"].id
    await login(other_client, s["teacher"].email)
    first = (await other_client.get(f"{TEACH}/dashboard")).json()
    assert [c["id"] for c in first["classes"]] == [str(cid)]
    assert await get_redis().get(f"follow:class:{cid}") is not None
    # The teacher leaves the class: the cached figures are no longer shown to them.
    await owner_db.execute(
        text("DELETE FROM class_teachers WHERE class_id = :c AND teacher_id = :t"),
        {"c": cid, "t": s["teacher"].id},
    )
    await owner_db.commit()
    assert (await other_client.get(f"{TEACH}/dashboard")).json()["classes"] == []
