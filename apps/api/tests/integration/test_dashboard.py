"""Learner home dashboard (REQ-GEN-007, REQ-PROG-009, §45): next lesson, notions at risk,
reviews due today and a recommended situation, per language; owner data only."""

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.seeds.situations import ensure_situations
from tests.factories import make_user
from tests.helpers import login
from tests.integration.test_learning_practice import LEARN, _setup
from tests.integration.test_memory import _make_due, _row, _speaks

DASH = "/api/v1/progress/dashboard"


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: str) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)


async def test_dashboard_says_what_to_learn_review_and_practise(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await ensure_situations(owner_db)
    await owner_db.commit()
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    # Nothing done yet: the first lesson of the course is next, nothing is at risk.
    first = (await client.get(DASH)).json()["languages"][0]
    assert first["language_code"] == "en"
    assert first["next_lesson"]["title"]
    assert first["next_lesson"]["status"] == "available"
    assert first["at_risk"] == [] and first["at_risk_count"] == 0
    assert first["recommendation"]["situation"]["slug"]

    # A wrong answer starts the lesson and meets "go / went"; once overdue it is at risk.
    fill = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    assert (await client.post(fill, json={"answer": {"answers": ["walk"]}})).status_code == 200
    row = await _row(owner_db, s["learner"], "go / went")
    await owner_db.execute(
        text("UPDATE learner_notions SET status = 'learning', repetitions = 1 WHERE id = :i"),
        {"i": row.id},
    )
    await owner_db.commit()
    await _make_due(owner_db, row.id)
    later = (await client.get(DASH)).json()["languages"][0]
    assert later["next_lesson"]["lesson_id"] == first["next_lesson"]["lesson_id"]
    assert later["next_lesson"]["status"] == "in_progress"
    assert later["at_risk_count"] >= 1
    assert "go / went" in {n["front"] for n in later["at_risk"]}
    assert later["due_today"] >= 1

    # Parcours 2 switched off: no situation is recommended.
    await owner_db.execute(
        text("UPDATE learner_languages SET path_communication_enabled = false WHERE user_id = :u"),
        {"u": s["learner"].id},
    )
    await owner_db.commit()
    assert (await client.get(DASH)).json()["languages"][0]["recommendation"] is None


async def test_dashboard_is_personal_and_for_learners_only(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    other = await make_user(owner_db, s["learner"].role, school=s["school"])
    await login(client, other.email)
    assert (await client.get(DASH)).json() == {"languages": []}
    await login(client, s["teacher"].email)
    assert (await client.get(DASH)).status_code == 403
