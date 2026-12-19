"""Memorisation (Phase 9): Parcours 1 answers feed the SRS, daily queue, flashcard reviews,
suspension, replay of append-only events, personal notions from corrections, the memory
curve, and isolation (IDOR + RLS)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.domain.srs import DEFAULT_CONFIG, replay
from app.modules.content.models import Notion
from app.modules.identity.models import User, UserRole
from app.modules.learning.models import LearnerLanguage, LevelSource
from app.modules.memory import engine
from app.modules.memory.models import LearnerNotion, LearningPath, ReviewEvent, SourceType
from app.modules.platform.models import PlatformSetting
from tests.factories import enroll, make_user
from tests.helpers import login
from tests.integration.test_content import _school
from tests.integration.test_learning_practice import LEARN, _good, _setup

MEM = "/api/v1/memory"


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: str) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)


async def _speaks(db: AsyncSession, user: User, code: str = "en") -> None:
    db.add(
        LearnerLanguage(
            id=uuid7(),
            user_id=user.id,
            language_code=code,
            level="B1",
            level_source=LevelSource.SCHOOL,
        )
    )
    await db.commit()


async def _row(db: AsyncSession, user: User, front: str) -> LearnerNotion:
    row = await db.scalar(
        select(LearnerNotion)
        .join(Notion, Notion.id == LearnerNotion.notion_id)
        .where(LearnerNotion.user_id == user.id, Notion.front == front)
        .execution_options(populate_existing=True)
    )
    assert row is not None, front
    return row


async def _make_due(db: AsyncSession, row_id: uuid.UUID) -> None:
    await db.execute(
        text("UPDATE learner_notions SET due_at = now() - interval '1 day' WHERE id = :i"),
        {"i": row_id},
    )
    await db.commit()


async def _pass_lesson(client: AsyncClient, lesson_id: str) -> dict[str, Any]:
    attempt = (await client.post(f"{LEARN}/lessons/{lesson_id}/assessment")).json()
    answers = [{"exercise_id": e["id"], "answer": _good(e)} for e in attempt["exercises"]]
    done = await client.post(
        f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit", json={"answers": answers}
    )
    assert done.status_code == 200, done.text
    return dict(done.json())


async def test_answers_feed_the_memory_and_the_daily_review(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    learner = s["learner"]
    assert (await client.get(f"{MEM}/en/notions")).json()["items"] == []

    # A wrong practice answer: the notion enters the memory with a failure (q = 1).
    fill = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    assert (await client.post(fill, json={"answer": {"answers": ["walk"]}})).status_code == 200
    row = await _row(owner_db, learner, "go / went")
    assert row.status.value == "learning" and row.lapses == 1
    assert row.due_at is not None and row.due_at > datetime.now(UTC) + timedelta(hours=20)
    events = (await owner_db.scalars(select(ReviewEvent))).all()
    assert [(e.source.value, e.grade, e.exercise_type) for e in events] == [
        ("lesson", 1, "fill_blank")
    ]

    # Passing the assessment: both notions are reviewed; validation adds the lesson source.
    result = await _pass_lesson(client, s["lessons"][0])
    assert result["passed"] is True
    listed = (await client.get(f"{MEM}/en/notions")).json()["items"]
    assert sorted(n["front"] for n in listed) == ["go / went", "word order"]
    word_order = next(n for n in listed if n["front"] == "word order")
    assert {(src["source_type"], src["label"]) for src in word_order["sources"]} == {
        ("exercise", "Past simple 1"),
        ("lesson", "Past simple 1"),
    }
    assert word_order["personal"] is False
    # One notion met in several places stays one row (DEC-024).
    count = await owner_db.scalar(
        text("SELECT count(*) FROM learner_notions WHERE user_id = :u"), {"u": learner.id}
    )
    assert count == 2

    # Nothing is due today; once due, the notion is in today's session.
    today = (await client.get(f"{MEM}/en/due")).json()
    assert today["due_count"] == 0 and today["cards"] == [] and today["total"] == 2
    assert today["next_due_at"] is not None
    target = await _row(owner_db, learner, "word order")
    await _make_due(owner_db, target.id)
    today = (await client.get(f"{MEM}/en/due")).json()
    assert today["due_count"] == 1
    card = today["cards"][0]
    assert (card["front"], card["back"], card["is_new"]) == ("word order", "x", False)

    event = str(uuid.uuid4())
    body = {
        "learner_notion_id": card["learner_notion_id"],
        "self_rating": "good",
        "client_event_id": event,
        "response_time_ms": 4000,
    }
    reviewed = await client.post(f"{MEM}/reviews", json=body)
    assert reviewed.status_code == 200, reviewed.text
    out = reviewed.json()
    assert out["duplicate"] is False and out["grade"] == 4
    assert out["learner_notion"]["due_at"] > datetime.now(UTC).isoformat()
    again = (await client.post(f"{MEM}/reviews", json=body)).json()
    assert again["duplicate"] is True
    assert again["learner_notion"]["state_version"] == out["learner_notion"]["state_version"]
    assert (await client.get(f"{MEM}/en/due")).json()["due_count"] == 0

    detail = (await client.get(f"{MEM}/notions/{card['learner_notion_id']}")).json()
    assert detail["history"][0]["source"] == "flashcard"
    assert detail["curve"] and all(0 <= p["retention"] <= 1 for p in detail["curve"])


async def test_ratings_suspension_and_language_scope(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    await _pass_lesson(client, s["lessons"][0])
    row = await _row(owner_db, s["learner"], "go / went")
    await _make_due(owner_db, row.id)

    def rating(value: str) -> dict[str, Any]:
        return {
            "learner_notion_id": str(row.id),
            "self_rating": value,
            "client_event_id": str(uuid.uuid4()),
        }

    assert (await client.post(f"{MEM}/reviews", json=rating("again"))).json()["grade"] == 1
    hard = (await client.post(f"{MEM}/reviews", json=rating("hard"))).json()
    assert hard["grade"] == 3

    # Paused: out of the queue, no review accepted; reactivated: back in the schedule.
    paused = await client.patch(f"{MEM}/notions/{row.id}", json={"status": "suspended"})
    assert paused.status_code == 200 and paused.json()["status"] == "suspended"
    await _make_due(owner_db, row.id)
    assert (await client.get(f"{MEM}/en/due")).json()["due_count"] == 0
    refused = await client.post(f"{MEM}/reviews", json=rating("good"))
    assert refused.status_code == 409 and refused.json()["code"] == "notion_suspended"
    filtered = (await client.get(f"{MEM}/en/notions", params={"status": "suspended"})).json()
    assert [n["front"] for n in filtered["items"]] == ["go / went"]
    back = await client.patch(f"{MEM}/notions/{row.id}", json={"status": "active"})
    assert back.json()["status"] in {"learning", "review", "fragile"}
    assert (await client.get(f"{MEM}/en/due")).json()["due_count"] == 1

    # Another language: separate memory; a language the learner does not study: 404.
    await _speaks(owner_db, s["learner"], "de")
    assert (await client.get(f"{MEM}/de/due")).json()["total"] == 0
    assert (await client.get(f"{MEM}/de/notions")).json()["items"] == []
    assert (await client.get(f"{MEM}/fr/due")).status_code == 404
    search = (await client.get(f"{MEM}/en/notions", params={"q": "ORDER"})).json()
    assert [n["front"] for n in search["items"]] == ["word order"]


async def test_events_replay_to_the_stored_state(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """REQ-SRS-014: late (offline) events are placed in order; the stored state is exactly the
    replay of all events, whatever their arrival order."""
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    await _pass_lesson(client, s["lessons"][0])
    row = await _row(owner_db, s["learner"], "word order")
    now = datetime.now(UTC)
    for days, value in ((3, "good"), (10, "hard"), (6, "again")):  # arrival out of order
        resp = await client.post(
            f"{MEM}/reviews",
            json={
                "learner_notion_id": str(row.id),
                "self_rating": value,
                "client_event_id": str(uuid.uuid4()),
                "reviewed_at": (now - timedelta(days=days)).isoformat(),
            },
        )
        assert resp.status_code == 200, resp.text
    future = await client.post(
        f"{MEM}/reviews",
        json={
            "learner_notion_id": str(row.id),
            "self_rating": "good",
            "client_event_id": str(uuid.uuid4()),
            "reviewed_at": (now + timedelta(days=2)).isoformat(),
        },
    )
    assert future.status_code == 200
    adjusted = await owner_db.scalar(
        select(ReviewEvent.clock_adjusted)
        .where(ReviewEvent.learner_notion_id == row.id)
        .order_by(ReviewEvent.reviewed_at.desc())
        .limit(1)
    )
    assert adjusted is True

    stored = await _row(owner_db, s["learner"], "word order")
    events = (
        await owner_db.scalars(select(ReviewEvent).where(ReviewEvent.learner_notion_id == row.id))
    ).all()
    start = await engine.initial_state(
        owner_db, stored, DEFAULT_CONFIG, min(e.reviewed_at for e in events)
    )
    expected = replay(start, [engine.review_input(e) for e in events], fuzz_seed=str(row.id))
    assert stored.due_at == expected.due_at
    assert (stored.repetitions, stored.lapses) == (expected.repetitions, expected.lapses)
    assert stored.easiness == pytest.approx(expected.easiness)
    assert stored.interval_days == pytest.approx(expected.interval_days)


async def test_corrections_become_personal_notions(
    client: AsyncClient, owner_db: AsyncSession, app_engine: Any
) -> None:
    """REQ-SRS-015: an error found in a corrected free text is a notion of the learner's own,
    to review; staff never see it."""
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    answer = {"answer": {"text": "Last weekend i visited my grandmother and we cooked."}}
    done = await client.post(f"{LEARN}/exercises/{s['ids']['free']}/answer", json=answer)
    assert done.status_code == 200, done.text
    listed = (await client.get(f"{MEM}/en/notions", params={"kind": "error_pattern"})).json()
    [mine] = listed["items"]
    assert (mine["front"], mine["back"], mine["personal"]) == ("I", "« i » → « I »", True)
    assert mine["status"] == "learning"  # recorded as an error: back tomorrow
    assert mine["sources"][0]["source_type"] == "correction"

    from app.core.rls import set_rls_context

    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(
            session, role="teacher", user_id=s["teacher"].id, school_id=s["school"].id
        )
        assert (
            await session.scalar(text("SELECT count(*) FROM notions WHERE owner_id IS NOT NULL"))
            == 0
        )
        for table in ("learner_notions", "review_events", "notion_sources"):
            assert await session.scalar(text(f"SELECT count(*) FROM {table}")) == 0  # noqa: S608


async def test_memory_is_private_to_its_learner(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession, app_engine: Any
) -> None:
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    await _pass_lesson(client, s["lessons"][0])
    row = await _row(owner_db, s["learner"], "word order")

    school_b = await _school(owner_db, "École B")
    outsider = await make_user(owner_db, UserRole.STUDENT, school=school_b)
    classmate = await make_user(owner_db, UserRole.STUDENT, school=s["school"])
    await enroll(owner_db, s["class"], classmate)
    for user in (outsider, classmate):
        await _speaks(owner_db, user)
        await login(other_client, user.email)
        assert (await other_client.get(f"{MEM}/notions/{row.id}")).status_code == 404
        patch = await other_client.patch(f"{MEM}/notions/{row.id}", json={"status": "suspended"})
        assert patch.status_code == 404
        review = await other_client.post(
            f"{MEM}/reviews",
            json={
                "learner_notion_id": str(row.id),
                "self_rating": "easy",
                "client_event_id": str(uuid.uuid4()),
            },
        )
        assert review.status_code == 404
        assert (await other_client.get(f"{MEM}/en/notions")).json()["items"] == []
        assert (await other_client.get(f"{MEM}/en/due")).json()["total"] == 0
    # Staff have no access to these routes at all.
    await login(other_client, s["teacher"].email)
    assert (await other_client.get(f"{MEM}/en/due")).status_code == 403

    from app.core.rls import set_rls_context

    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(
            session, role="student", user_id=classmate.id, student_school_ids=[s["school"].id]
        )
        for table in ("learner_notions", "review_events", "notion_sources"):
            assert await session.scalar(text(f"SELECT count(*) FROM {table}")) == 0  # noqa: S608
    # Review events are append-only, even for their owner.
    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(
            session, role="student", user_id=s["learner"].id, student_school_ids=[s["school"].id]
        )
        assert await session.scalar(text("SELECT count(*) FROM review_events")) == 2
        updated = await session.execute(text("UPDATE review_events SET grade = 5"))
        deleted = await session.execute(text("DELETE FROM review_events"))
        assert updated.rowcount == 0 and deleted.rowcount == 0  # type: ignore[attr-defined]


async def test_new_notions_respect_the_daily_limit_and_the_curve(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    owner_db.add(PlatformSetting(key="srs_daily_new_limit", value=2))
    await owner_db.commit()
    encounter = engine.Encounter(
        SourceType.LESSON, uuid.UUID(s["lessons"][0]), LearningPath.SCHOOL, s["school"].id, "L1"
    )
    for i in range(4):
        notion = Notion(
            id=uuid7(),
            language_code="en",
            kind="vocabulary",
            normalized_key=f"word {i}",
            scope="school",
            school_id=s["school"].id,
            front=f"word {i}",
            back=f"mot {i}",
            examples=[f"A sentence with word {i}."],
            base_difficulty=2,
        )
        owner_db.add(notion)
        await owner_db.flush()
        await engine.meet(owner_db, s["learner"].id, notion, encounter)
    await owner_db.commit()

    today = (await client.get(f"{MEM}/en/due")).json()
    assert today["new_count"] == 2 and today["counts"]["new"] == 4
    first = today["cards"][0]
    assert first["is_new"] is True and first["examples"]
    await client.post(
        f"{MEM}/reviews",
        json={
            "learner_notion_id": first["learner_notion_id"],
            "self_rating": "easy",
            "client_event_id": str(uuid.uuid4()),
        },
    )
    # One new notion seen today: one left for today.
    assert (await client.get(f"{MEM}/en/due")).json()["new_count"] == 1

    curve = (await client.get(f"{MEM}/en/forgetting-curve")).json()
    assert curve["tracked"] == 1 and len(curve["forecast"]) == 31
    assert all(p["if_you_review"] >= p["if_you_stop"] - 1e-6 for p in curve["forecast"])
    assert curve["forecast"][-1]["if_you_stop"] < curve["forecast"][0]["if_you_stop"]
    assert len(curve["upcoming"]) == 14 and sum(d["count"] for d in curve["upcoming"]) == 1
    assert curve["reviews"][-1]["count"] == 1 and len(curve["reviews"]) == 30


async def test_parcours_1_errors_count_as_recurring_errors(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """AI_ARCHITECTURE §10: errors of both paths feed `learner_error_stats`; three in 30 days
    make a recurring error, used by Parcours 2 (recommendation and AI profile)."""
    from app.modules.communication.service import recurring_errors
    from app.modules.memory.models import LearnerErrorStat

    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    fill = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    for _ in range(3):
        assert (await client.post(fill, json={"answer": {"answers": ["walk"]}})).status_code == 200
    assert (await client.post(fill, json={"answer": _good_fill()})).status_code == 200
    stat = await owner_db.scalar(select(LearnerErrorStat))
    assert stat is not None
    assert (stat.path, stat.occurrences, len(stat.recent)) == ("school", 3, 3)
    found = await recurring_errors(owner_db, s["learner"].id, "en", datetime.now(UTC))
    assert [n.front for n in found] == ["go / went"]


def _good_fill() -> dict[str, Any]:
    return {"answers": ["walked"]}
