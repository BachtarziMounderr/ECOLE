"""Learner progress and history (Phase 12, §31, §32): summaries per language, skills, results,
weekly evolution, the ten kinds of history events, filters, pagination, isolation."""

import base64
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.domain.srs import ExerciseType, ReviewInput, ReviewSource, SelfRating
from app.modules.content.models import Notion
from app.modules.identity.models import UserRole
from app.modules.learning.models import LearnerLanguage, LevelSource
from app.modules.memory import engine
from app.modules.memory.models import LearnerNotion, NotionLapse
from app.modules.progress.models import LevelChange, LevelChangeReason
from app.seeds.situations import ensure_situations
from tests.factories import make_user
from tests.helpers import login
from tests.integration.test_communication import COM, _say, _start
from tests.integration.test_learning_practice import LEARN, _good, _setup

PRO = "/api/v1/progress"
HIST = "/api/v1/history"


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


async def _activity(client: AsyncClient, owner_db: AsyncSession) -> dict[str, Any]:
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
    assert (await client.post(fill, json={"answer": {"answers": ["walk"]}})).status_code == 200
    assert (await client.post(fill, json={"answer": {"answers": ["walked"]}})).status_code == 200
    attempt = (await client.post(f"{LEARN}/lessons/{s['lessons'][0]}/assessment")).json()
    answers = [{"exercise_id": e["id"], "answer": _good(e)} for e in attempt["exercises"]]
    submitted = await client.post(
        f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit", json={"answers": answers}
    )
    assert submitted.status_code == 200
    conv = await _start(client, "weekend-story")
    for line in (
        "Yesterday I go to the market and I buyed apples.",
        "I visited my grandmother in Oran.",
        "We cooked a big couscous together.",
        "Then we watched a film at home.",
    ):
        assert (await _say(client, conv["id"], line)).status_code == 200
    assert (await client.post(f"{COM}/conversations/{conv['id']}/end")).status_code == 200

    # A notion learned well, then forgotten (lapse), and a level change.
    row = await owner_db.scalar(
        select(LearnerNotion)
        .join(Notion, Notion.id == LearnerNotion.notion_id)
        .where(LearnerNotion.user_id == learner.id, Notion.front == "word order")
    )
    assert row is not None
    config = await engine.srs_config(owner_db)
    now = utcnow()
    for days, rating in ((40, SelfRating.EASY), (30, SelfRating.EASY), (10, SelfRating.EASY)):
        await engine.record(
            owner_db,
            row,
            ReviewInput(
                event_id=str(uuid7()),
                reviewed_at=now - timedelta(days=days),
                source=ReviewSource.FLASHCARD,
                exercise_type=ExerciseType.FLASHCARD,
                self_rating=rating,
            ),
            config=config,
        )
    await engine.record(
        owner_db,
        row,
        ReviewInput(
            event_id=str(uuid7()),
            reviewed_at=now - timedelta(hours=1),
            source=ReviewSource.FLASHCARD,
            exercise_type=ExerciseType.FLASHCARD,
            self_rating=SelfRating.AGAIN,
        ),
        config=config,
    )
    owner_db.add(
        LevelChange(
            id=uuid7(),
            user_id=learner.id,
            language_code="en",
            from_level="A2",
            to_level="B1",
            reason=LevelChangeReason.PROPOSAL_UP,
            changed_at=now - timedelta(days=2),
        )
    )
    await owner_db.commit()
    lapses = await owner_db.scalar(select(NotionLapse).where(NotionLapse.user_id == learner.id))
    assert lapses is not None, "the failed review of a learned notion is a lapse"
    return s


async def test_progress_summary_and_language_detail(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await _activity(client, owner_db)
    overview = (await client.get(f"{PRO}/overview")).json()
    [en] = overview["languages"]
    assert en["language_code"] == "en" and en["name_fr"] == "Anglais" and en["level"] == "B1"
    assert en["p1"]["lessons_validated"] == 1 and en["p1"]["avg_score"] == 100.0
    assert en["p2"]["conversations"] == 1 and en["p2"]["avg_score"] is not None
    assert en["notions"]["total"] >= 2
    assert en["regularity"]["active_days_30d"] >= 1 and en["regularity"]["reviews_done_30d"] > 0
    assert overview["lessons_validated"] == 1 and overview["conversations"] == 1

    detail = (await client.get(f"{PRO}/en")).json()
    skills = {s["skill"]: s for s in detail["by_skill"]}
    assert set(skills) == {"vocabulary", "grammar", "reading", "listening", "writing"}
    assert skills["grammar"]["attempts"] >= 1
    assert {r["type"] for r in detail["results"]} == {"assessment", "conversation"}
    assert len(detail["weekly"]) == 12 and detail["weekly"][-1]["reviews"] > 0
    assert all(n["status"] in ("fragile", "learning", "review", "new") for n in detail["to_review"])
    assert detail["level_history"][0]["to_level"] == "B1"
    assert (await client.get(f"{PRO}/de")).status_code == 404


async def test_history_feed_filters_and_pages(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _activity(client, owner_db)
    full = (await client.get(HIST, params={"limit": 100})).json()
    kinds = {e["type"] for e in full["items"]}
    assert kinds == {
        "lesson",
        "exercise",
        "assessment",
        "review",
        "error",
        "notion_learned",
        "notion_forgotten",
        "correction",
        "conversation",
        "level_change",
    }
    times = [e["occurred_at"] for e in full["items"]]
    assert times == sorted(times, reverse=True)

    only = (await client.get(HIST, params={"type": ["conversation", "level_change"]})).json()
    assert {e["type"] for e in only["items"]} == {"conversation", "level_change"}
    assert (await client.get(HIST, params={"language": "de"})).json()["items"] == []
    assert (await client.get(HIST, params={"type": "nope"})).status_code == 422
    assert (await client.get(HIST, params={"cursor": "%%%"})).status_code == 422
    naive = base64.urlsafe_b64encode(b'{"at": "2026-01-01T00:00:00", "key": "x"}').decode()
    assert (await client.get(HIST, params={"cursor": naive})).status_code == 422

    seen: list[str] = []
    cursor = None
    while True:
        params: dict[str, Any] = {"limit": 4}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get(HIST, params=params)).json()
        seen += [e["id"] for e in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == [e["id"] for e in full["items"]]

    # Isolation: another learner sees nothing of it; staff have no access.
    other = await make_user(owner_db, UserRole.STUDENT)
    await login(other_client, other.email)
    assert (await other_client.get(HIST)).json()["items"] == []
    assert (await other_client.get(f"{PRO}/overview")).json()["languages"] == []
    await login(other_client, s["teacher"].email)
    assert (await other_client.get(HIST)).status_code == 403
    assert (await other_client.get(f"{PRO}/overview")).status_code == 403
