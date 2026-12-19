"""Offline mode (Phase 13, §34, DEC-039/076): download package, replay of offline events
(idempotence, server grading, clock bounds, revoked access), changes feed and isolation."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.learning.models import AttemptContext, ExerciseAttempt
from app.modules.memory.models import ReviewEvent
from tests.factories import make_user
from tests.helpers import login
from tests.integration.test_learning_practice import LEARN, _setup
from tests.integration.test_memory import _make_due, _row, _speaks

MEM = "/api/v1/memory"
SYNC = "/api/v1/sync"


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: str) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)


def _event(kind: str, payload: dict[str, Any], at: datetime | None = None) -> dict[str, Any]:
    return {
        "client_event_id": str(uuid.uuid4()),
        "type": kind,
        "occurred_at": (at or datetime.now(UTC)).isoformat(),
        "payload": payload,
    }


async def _ready(client: AsyncClient, owner_db: AsyncSession) -> dict[str, Any]:
    """The learner of `_setup` speaks English and has met "go / went" (a wrong online answer)."""
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    fill = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    assert (await client.post(fill, json={"answer": {"answers": ["walk"]}})).status_code == 200
    return s


async def test_package_holds_open_content_and_never_an_answer_key(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _ready(client, owner_db)
    response = await client.get(f"{MEM}/en/offline-package")
    assert response.status_code == 200, response.text
    package = response.json()
    assert package["language_code"] == "en" and package["package_version"] == 1
    expires = datetime.fromisoformat(package["expires_at"])
    assert timedelta(days=6) < expires - datetime.now(UTC) <= timedelta(days=7)
    assert package["state_cursor"] > 0
    # The notion met online is due tomorrow: in the package, with its card content.
    assert [c["front"] for c in package["cards"]] == ["go / went"]
    # Lesson 1 only (lesson 2 is locked until lesson 1 is validated), its text and its
    # deterministic practice items; the free text needs the AI and the assessment stays online.
    assert [lesson["id"] for lesson in package["lessons"]] == [s["lessons"][0]]
    lesson = package["lessons"][0]
    assert [b["kind"] for b in lesson["blocks"]] == ["text"]
    assert {e["id"] for e in lesson["exercises"]} == {s["ids"]["fill"], s["ids"]["match"]}
    fill = next(e for e in lesson["exercises"] if e["id"] == s["ids"]["fill"])
    assert fill["expected"] == {"answers": ["walked"]}
    raw = json.dumps(package)
    assert "answer_key" not in raw and "correct_index" not in raw
    assert s["ids"]["mcq"] not in raw and s["ids"]["order"] not in raw


async def test_package_hides_expected_answers_of_assessed_practice(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """When no item is marked `assessment`, every gradable item counts: its expected answer is
    not shipped before the lesson is validated (DEC-069), the item itself still is."""
    s = await _ready(client, owner_db)
    await owner_db.execute(
        text("UPDATE exercises SET usage = 'practice' WHERE lesson_id = :l"),
        {"l": s["lessons"][0]},
    )
    await owner_db.commit()
    package = (await client.get(f"{MEM}/en/offline-package")).json()
    exercises = package["lessons"][0]["exercises"]
    assert {e["type"] for e in exercises} == {"mcq", "ordering", "fill_blank", "matching"}
    assert all(e["expected"] is None and e["explanation"] is None for e in exercises)


async def test_sync_replays_offline_events_once_and_grades_on_the_server(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _ready(client, owner_db)
    row = await _row(owner_db, s["learner"], "go / went")
    await _make_due(owner_db, row.id)
    review = _event(
        "review",
        {"learner_notion_id": str(row.id), "self_rating": "good", "response_time_ms": 3000},
        datetime.now(UTC) - timedelta(hours=2),
    )
    # The client cannot claim a verdict: only the answer travels, the server grades it.
    wrong = _event(
        "exercise_answer",
        {"exercise_id": s["ids"]["fill"], "answer": {"answers": ["goed"]}, "is_correct": True},
    )
    right = _event(
        "exercise_answer", {"exercise_id": s["ids"]["fill"], "answer": {"answers": ["walked"]}}
    )
    free = _event("exercise_answer", {"exercise_id": s["ids"]["free"], "answer": {"text": "Hi"}})
    broken = _event("review", {"learner_notion_id": str(row.id), "self_rating": "perfect"})
    gone = _event("exercise_answer", {"exercise_id": str(uuid.uuid4()), "answer": {}})
    batch = {"device_id": "device-1", "events": [review, wrong, right, free, broken, gone]}

    response = await client.post(SYNC, json=batch)
    assert response.status_code == 200, response.text
    results = {r["client_event_id"]: r for r in response.json()["results"]}
    assert results[review["client_event_id"]]["status"] == "accepted"
    assert results[wrong["client_event_id"]]["verdict"]["is_correct"] is False
    assert results[wrong["client_event_id"]]["verdict"]["expected"] == {"answers": ["walked"]}
    assert results[right["client_event_id"]]["verdict"]["is_correct"] is True
    assert (
        results[free["client_event_id"]]["status"],
        results[free["client_event_id"]]["error_code"],
    ) == (
        "rejected",
        "needs_connection",
    )
    assert results[broken["client_event_id"]]["error_code"] == "invalid_event"
    assert results[gone["client_event_id"]]["error_code"] == "access_revoked"

    attempts = (
        await owner_db.scalars(
            select(ExerciseAttempt).where(
                ExerciseAttempt.context == AttemptContext.OFFLINE_PRACTICE
            )
        )
    ).all()
    assert sorted(a.is_correct for a in attempts) == [False, True]
    event = await owner_db.get(ReviewEvent, uuid.UUID(review["client_event_id"]))
    assert event is not None and event.device_id == "device-1"

    # The same batch again (lost response, retry): nothing is recorded twice.
    again = (await client.post(SYNC, json=batch)).json()["results"]
    statuses = {r["client_event_id"]: r["status"] for r in again}
    assert statuses[review["client_event_id"]] == "duplicate"
    assert statuses[wrong["client_event_id"]] == "duplicate"
    count = await owner_db.scalar(
        select(text("count(*)"))
        .select_from(ExerciseAttempt)
        .where(ExerciseAttempt.context == AttemptContext.OFFLINE_PRACTICE)
    )
    assert count == 2


async def test_sync_bounds_the_device_clock(client: AsyncClient, owner_db: AsyncSession) -> None:
    s = await _ready(client, owner_db)
    row = await _row(owner_db, s["learner"], "go / went")
    old = _event(
        "review",
        {"learner_notion_id": str(row.id), "self_rating": "hard"},
        datetime.now(UTC) - timedelta(days=90),
    )
    future = _event(
        "review",
        {"learner_notion_id": str(row.id), "self_rating": "good"},
        datetime.now(UTC) + timedelta(days=3),
    )
    out = (await client.post(SYNC, json={"device_id": "d", "events": [old, future]})).json()
    assert [r["status"] for r in out["results"]] == ["accepted", "accepted"]
    events = {
        str(e.id): e
        for e in (await owner_db.scalars(select(ReviewEvent).where(ReviewEvent.device_id == "d")))
    }
    now = datetime.now(UTC)
    assert events[old["client_event_id"]].clock_adjusted is True
    assert events[old["client_event_id"]].reviewed_at >= now - timedelta(days=31)
    assert events[future["client_event_id"]].reviewed_at <= now + timedelta(minutes=6)


async def test_sync_isolation_and_revoked_access(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _ready(client, owner_db)
    row = await _row(owner_db, s["learner"], "go / went")
    # Another learner cannot review this learner's notion, nor reuse their event ids.
    intruder = await make_user(owner_db, s["learner"].role, school=s["school"])
    await login(other_client, intruder.email)
    foreign = _event("review", {"learner_notion_id": str(row.id), "self_rating": "easy"})
    out = (await other_client.post(SYNC, json={"device_id": "x", "events": [foreign]})).json()
    assert out["results"][0]["error_code"] == "resource_not_found"
    mine = _event("review", {"learner_notion_id": str(row.id), "self_rating": "good"})
    assert (await client.post(SYNC, json={"device_id": "a", "events": [mine]})).status_code == 200
    reuse = {**mine, "payload": {"learner_notion_id": str(row.id), "self_rating": "easy"}}
    out = (await other_client.post(SYNC, json={"device_id": "x", "events": [reuse]})).json()
    assert out["results"][0]["status"] == "rejected"
    # Packages and changes are personal.
    assert (await other_client.get(f"{MEM}/en/offline-package")).status_code == 404
    changes = (await other_client.get(f"{SYNC}/changes")).json()
    assert changes["notions"] == []

    # The learner leaves the school: offline answers to its lessons are no longer accepted,
    # reviews of their own notions still are (notions belong to the learner, DEC-008).
    await owner_db.execute(
        text("UPDATE class_enrollments SET status = 'left' WHERE user_id = :u"),
        {"u": s["learner"].id},
    )
    await owner_db.commit()
    late = _event(
        "exercise_answer", {"exercise_id": s["ids"]["fill"], "answer": {"answers": ["walked"]}}
    )
    # Access is checked before the type: a closed free text says nothing about itself.
    closed_free = _event("exercise_answer", {"exercise_id": s["ids"]["free"], "answer": {}})
    review = _event("review", {"learner_notion_id": str(row.id), "self_rating": "good"})
    events = [late, closed_free, review]
    out = (await client.post(SYNC, json={"device_id": "a", "events": events})).json()
    by_id = {r["client_event_id"]: r for r in out["results"]}
    assert by_id[late["client_event_id"]]["error_code"] == "access_revoked"
    assert by_id[closed_free["client_event_id"]]["error_code"] == "access_revoked"
    assert by_id[review["client_event_id"]]["status"] == "accepted"


async def test_changes_feed_pages_by_state_version(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _ready(client, owner_db)
    first = (await client.get(f"{SYNC}/changes", params={"since": 0, "language": "en"})).json()
    assert [n["language_code"] for n in first["notions"]] == ["en"]
    assert first["has_more"] is False
    cursor = first["next_cursor"]
    assert (await client.get(f"{SYNC}/changes", params={"since": cursor})).json()["notions"] == []
    row = await _row(owner_db, s["learner"], "go / went")
    review = _event("review", {"learner_notion_id": str(row.id), "self_rating": "good"})
    await client.post(SYNC, json={"device_id": "a", "events": [review]})
    later = (await client.get(f"{SYNC}/changes", params={"since": cursor})).json()
    assert [n["learner_notion_id"] for n in later["notions"]] == [str(row.id)]
    assert later["next_cursor"] > cursor
    assert (await client.get(f"{SYNC}/changes", params={"since": -1})).status_code == 422


async def test_offline_endpoints_are_for_learners_only(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    await login(client, s["teacher"].email)
    assert (await client.get(f"{MEM}/en/offline-package")).status_code == 403
    assert (await client.post(SYNC, json={"device_id": "t", "events": []})).status_code == 403
    assert (await client.get(f"{SYNC}/changes")).status_code == 403


async def test_sync_refuses_oversized_batches(client: AsyncClient, owner_db: AsyncSession) -> None:
    await _ready(client, owner_db)
    events = [_event("review", {}) for _ in range(501)]
    response = await client.post(SYNC, json={"device_id": "d", "events": events})
    assert response.status_code == 422


async def test_sync_budgets_events_and_replayed_answers(
    client: AsyncClient, owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await _ready(client, owner_db)
    monkeypatch.setattr("app.modules.offline.service.ANSWERS_PER_DAY", 2)
    answer = {"exercise_id": s["ids"]["fill"], "answer": {"answers": ["walked"]}}
    first = [_event("exercise_answer", answer) for _ in range(2)]
    assert (await client.post(SYNC, json={"device_id": "a", "events": first})).status_code == 200
    # The same events again are duplicates and cost nothing; a third new answer is refused.
    assert (await client.post(SYNC, json={"device_id": "a", "events": first})).status_code == 200
    third = _event("exercise_answer", answer)
    response = await client.post(SYNC, json={"device_id": "a", "events": [third]})
    assert response.status_code == 429
    assert "Retry-After" in response.headers

    # Every event of a batch counts against the hourly event budget.
    monkeypatch.setattr("app.modules.offline.service.EVENTS_PER_HOUR", 3)
    row = await _row(owner_db, s["learner"], "go / went")
    reviews = [
        _event("review", {"learner_notion_id": str(row.id), "self_rating": "good"})
        for _ in range(4)
    ]
    response = await client.post(SYNC, json={"device_id": "a", "events": reviews})
    assert response.status_code == 429
