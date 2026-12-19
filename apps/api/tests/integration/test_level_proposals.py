"""Dynamic level adaptation (Phase 11, §21, DEC-012/021): proposals from the Parcours 1 and
Parcours 2 windows, confirmation by the learner, reinforcement of the lower level, history,
no re-proposal before the window is renewed, and isolation (IDOR + RLS)."""

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.core.rls import set_rls_context
from app.domain.leveling import Direction
from app.modules.identity.models import UserRole
from app.modules.learning.models import (
    AssessmentAttempt,
    AttemptStatus,
    LearnerLanguage,
    LevelSource,
)
from app.modules.memory.models import LearningPath
from app.modules.organization.models import SchoolClass
from app.modules.platform.models import PlatformSetting
from app.modules.progress import service as progress
from app.modules.progress.models import LevelProposal, ProposalStatus
from app.seeds.situations import ensure_situations
from tests.factories import make_school, make_user
from tests.helpers import login
from tests.integration.test_communication import COM, GOOD, _learner, _say, _start
from tests.integration.test_learning_practice import LEARN, _setup

PRO = "/api/v1/progress"
TOUCHED = ("level_window_lessons", "level_window_conversations", "level_reinforcement_days")


@pytest.fixture(autouse=True)
async def _settings(owner_db: AsyncSession) -> AsyncIterator[None]:
    await ensure_situations(owner_db)
    await owner_db.commit()
    yield
    await owner_db.execute(delete(PlatformSetting).where(PlatformSetting.key.in_(TOUCHED)))
    await owner_db.commit()


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: Any) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)
    monkeypatch.setattr("app.modules.communication.router.enqueue", fake_enqueue)


async def _set(db: AsyncSession, key: str, value: Any) -> None:
    row = await db.get(PlatformSetting, key)
    if row is None:
        db.add(PlatformSetting(key=key, value=value))
    else:
        row.value = value
    await db.commit()


async def _speaks(db: AsyncSession, user_id: uuid.UUID, level: str = "B1") -> None:
    db.add(
        LearnerLanguage(
            id=uuid7(),
            user_id=user_id,
            language_code="en",
            level=level,
            level_source=LevelSource.SCHOOL,
        )
    )
    await db.commit()


def _answer(exercise: dict[str, Any], good: bool) -> dict[str, Any]:
    if exercise["type"] == "mcq":
        options = exercise["prompt"]["options"]
        return {"choice": options.index("went") if good else (options.index("went") + 1) % 2}
    words = ["I", "went", "home", "yesterday"]
    return {"sequence": words if good else list(reversed(words))}


async def _take(client: AsyncClient, lesson_id: str, *, good: bool) -> dict[str, Any]:
    attempt = (await client.post(f"{LEARN}/lessons/{lesson_id}/assessment")).json()
    answers = [{"exercise_id": e["id"], "answer": _answer(e, good)} for e in attempt["exercises"]]
    done = await client.post(
        f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit", json={"answers": answers}
    )
    assert done.status_code == 200, done.text
    return dict(done.json())


async def _proposals(client: AsyncClient) -> list[dict[str, Any]]:
    resp = await client.get(f"{PRO}/level-proposals")
    assert resp.status_code == 200, resp.text
    return list(resp.json())


async def _language(db: AsyncSession, user_id: uuid.UUID) -> LearnerLanguage:
    row = await db.scalar(
        select(LearnerLanguage)
        .where(LearnerLanguage.user_id == user_id, LearnerLanguage.language_code == "en")
        .execution_options(populate_existing=True)
    )
    assert row is not None
    return row


async def test_parcours_1_window_proposes_up_and_only_acceptance_changes_the_level(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await _set(owner_db, "level_window_lessons", 2)
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"].id)
    await _take(client, s["lessons"][0], good=True)
    assert await _proposals(client) == []  # window of 2 not complete yet
    await _take(client, s["lessons"][1], good=True)
    [proposal] = await _proposals(client)
    assert proposal["path"] == "school" and proposal["direction"] == "up"
    assert (proposal["from_level"], proposal["to_level"], proposal["window_avg"]) == (
        "B1",
        "B2",
        100.0,
    )
    # No change without the learner's confirmation (REQ-LVL-006); the learner is told (§33).
    assert (await _language(owner_db, s["learner"].id)).level == "B1"
    notices = (await client.get("/api/v1/notifications")).json()["items"]
    assert [(n["kind"], n["url"]) for n in notices] == [("level_proposal", "/app/progress?lang=en")]

    accepted = await client.post(f"{PRO}/level-proposals/{proposal['id']}/accept", json={})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["level"] == "B2" and accepted.json()["outcome"] == "level_up"
    language = await _language(owner_db, s["learner"].id)
    assert (language.level, language.level_source) == ("B2", LevelSource.LEVEL_CHANGE)
    # The class level is the school's (REQ-LVL-008).
    cls = await owner_db.get(SchoolClass, s["class"].id, populate_existing=True)
    assert cls is not None and cls.cefr_level == s["class"].cefr_level
    history = (await client.get(f"{PRO}/en/level-history")).json()
    assert [(h["from_level"], h["to_level"], h["reason"]) for h in history] == [
        ("B1", "B2", "proposal_up")
    ]
    again = await client.post(f"{PRO}/level-proposals/{proposal['id']}/accept", json={})
    assert again.status_code == 409 and again.json()["code"] == "not_pending"
    assert await _proposals(client) == []


async def test_reinforce_lower_keeps_the_level_unless_explicitly_lowered(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await _set(owner_db, "level_window_lessons", 1)
    await _set(owner_db, "level_reinforcement_days", 10)
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"].id)
    await _take(client, s["lessons"][0], good=False)
    [proposal] = await _proposals(client)
    assert (proposal["direction"], proposal["to_level"]) == ("reinforce_lower", "A2")

    out = (await client.post(f"{PRO}/level-proposals/{proposal['id']}/accept", json={})).json()
    assert (out["level"], out["reinforcement_level"], out["outcome"]) == (
        "B1",
        "A2",
        "reinforcement",
    )
    language = await _language(owner_db, s["learner"].id)
    assert language.level == "B1" and language.reinforcement_until is not None
    remaining = language.reinforcement_until - utcnow()
    assert timedelta(days=9) < remaining <= timedelta(days=10)
    # Parcours 2 conversations use the reinforced level meanwhile.
    overview = (await client.get(f"{COM}/en")).json()
    assert (overview["level"], overview["personal_level"]) == ("A2", "B1")
    assert overview["reinforcement_until"] is not None
    assert (await client.get(f"{PRO}/en/level")).json()["reinforcement_level"] == "A2"
    assert (await client.delete(f"{PRO}/en/reinforcement")).status_code == 204
    assert (await client.get(f"{COM}/en")).json()["level"] == "B1"

    # A new failed lesson after the decision renews the window of 1: a new proposal, and this
    # time the learner explicitly chooses to lower the level.
    await _take(client, s["lessons"][0], good=False)
    [second] = await _proposals(client)
    lowered = await client.post(
        f"{PRO}/level-proposals/{second['id']}/accept", json={"lower_level_change": True}
    )
    assert lowered.json()["level"] == "A2" and lowered.json()["outcome"] == "level_down"
    history = (await client.get(f"{PRO}/en/level-history")).json()
    assert [h["reason"] for h in history] == ["proposal_down"]


async def test_a_declined_proposal_waits_for_a_renewed_window(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """DEC-021: after a refusal, nothing is proposed again before the window has been entirely
    renewed by activities made after the decision."""
    await _set(owner_db, "level_window_lessons", 2)
    s = await _setup(client, owner_db)
    learner = s["learner"].id
    await _speaks(owner_db, learner)
    base = utcnow() - timedelta(hours=3)

    async def attempt(lesson: str, score: float, at_minutes: int) -> None:
        owner_db.add(
            AssessmentAttempt(
                id=uuid7(),
                user_id=learner,
                lesson_id=uuid.UUID(lesson),
                status=AttemptStatus.SCORED,
                exercise_ids=[],
                score=score,
                pass_threshold=70,
                passed=score >= 70,
                submitted_at=base + timedelta(minutes=at_minutes),
                scored_at=base + timedelta(minutes=at_minutes),
            )
        )
        await owner_db.commit()

    async def evaluate() -> LevelProposal | None:
        found = await progress.evaluate(owner_db, learner, "en", LearningPath.SCHOOL)
        await owner_db.commit()
        return found

    await attempt(s["lessons"][0], 30, 0)
    await attempt(s["lessons"][1], 40, 1)
    first = await evaluate()
    assert first is not None and first.direction is Direction.REINFORCE_LOWER
    assert await evaluate() is None  # one pending proposal per path
    declined = await client.post(f"{PRO}/level-proposals/{first.id}/decline")
    assert declined.status_code == 204
    assert await evaluate() is None  # the same window does not propose again
    base = utcnow()
    await attempt(s["lessons"][0], 20, 1)
    assert await evaluate() is None  # renewed by half only
    await attempt(s["lessons"][1], 20, 2)
    second = await evaluate()
    assert second is not None and second.id != first.id
    statuses = (
        await owner_db.scalars(
            select(LevelProposal.status)
            .where(LevelProposal.user_id == learner)
            .order_by(LevelProposal.created_at)
            .execution_options(populate_existing=True)
        )
    ).all()
    assert statuses == [ProposalStatus.DECLINED, ProposalStatus.PENDING]


async def test_parcours_2_window_and_stale_proposals(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await _set(owner_db, "level_window_conversations", 2)
    learner = await _learner(owner_db)
    await login(client, learner.email)
    for slug in ("weekend-story", "future-plans"):
        conv = await _start(client, slug)
        for i in range(4):
            assert (await _say(client, conv["id"], f"{GOOD} Turn {i}.")).status_code == 200
        ended = await client.post(f"{COM}/conversations/{conv['id']}/end")
        assert ended.json()["result"]["score"] == 100.0
    [proposal] = await _proposals(client)
    assert (proposal["path"], proposal["direction"], proposal["to_level"]) == (
        "communication",
        "up",
        "B2",
    )
    # A Parcours 1 proposal made meanwhile no longer applies once the level has changed.
    other = LevelProposal(
        id=uuid7(),
        user_id=learner.id,
        language_code="en",
        path=LearningPath.SCHOOL,
        direction=Direction.UP,
        from_level="B1",
        to_level="B2",
        window_avg=95,
        window_size=5,
        status=ProposalStatus.PENDING,
        created_at=utcnow(),
    )
    owner_db.add(other)
    await owner_db.commit()
    assert len(await _proposals(client)) == 2
    accepted = await client.post(f"{PRO}/level-proposals/{proposal['id']}/accept", json={})
    assert accepted.json()["level"] == "B2"
    assert await _proposals(client) == []
    stale = await client.post(f"{PRO}/level-proposals/{other.id}/accept", json={})
    assert stale.status_code == 409
    # Conversations at the new level start a new window.
    assert (await client.get(f"{COM}/en")).json()["level"] == "B2"


async def test_isolation(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession, app_engine: Any
) -> None:
    owner = await make_user(owner_db, UserRole.STUDENT)
    await _speaks(owner_db, owner.id)
    proposal = LevelProposal(
        id=uuid7(),
        user_id=owner.id,
        language_code="en",
        path=LearningPath.SCHOOL,
        direction=Direction.UP,
        from_level="B1",
        to_level="B2",
        window_avg=95,
        window_size=5,
        status=ProposalStatus.PENDING,
        created_at=utcnow(),
    )
    owner_db.add(proposal)
    await owner_db.commit()
    intruder = await make_user(owner_db, UserRole.STUDENT)
    await _speaks(owner_db, intruder.id)
    await login(other_client, intruder.email)
    assert await _proposals(other_client) == []
    for action in ("accept", "decline"):
        resp = await other_client.post(f"{PRO}/level-proposals/{proposal.id}/{action}", json={})
        assert resp.status_code == 404
    teacher = await make_user(owner_db, UserRole.TEACHER, school=await make_school(owner_db))
    await login(other_client, teacher.email)
    assert (await other_client.get(f"{PRO}/level-proposals")).status_code == 403
    await login(client, owner.email)
    assert len(await _proposals(client)) == 1
    assert (await client.get(f"{PRO}/de/level")).status_code == 404

    # RLS: a student session sees only its own proposals and level history.
    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(session, role="student", user_id=intruder.id, school_id=None)
        for table in ("level_proposals", "level_changes"):
            count = await session.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
            assert count == 0, table


async def test_lessons_below_the_level_do_not_count(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """Security review: retaking easy lessons of a lower level must not fill an "up" window."""
    await _set(owner_db, "level_window_lessons", 1)
    s = await _setup(client, owner_db)  # the course is B1
    await _speaks(owner_db, s["learner"].id, level="B2")
    await _take(client, s["lessons"][0], good=True)
    assert await _proposals(client) == []


async def test_reading_proposals_never_writes_and_a_level_change_expires_them(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """KI-027: GET hides an outdated proposal without writing; the level change expires it."""
    from app.modules.learning.models import LearnerLanguage
    from app.modules.learning.onboarding import expire_outdated_proposals

    learner = await _learner(owner_db)
    await login(client, learner.email)
    proposal = LevelProposal(
        id=uuid7(),
        user_id=learner.id,
        language_code="en",
        path=LearningPath.SCHOOL,
        direction=Direction.UP,
        from_level="B1",
        to_level="B2",
        window_avg=95,
        window_size=5,
        status=ProposalStatus.PENDING,
        created_at=utcnow(),
    )
    owner_db.add(proposal)
    await owner_db.commit()
    assert [p["id"] for p in await _proposals(client)] == [str(proposal.id)]
    # A placement test moved the learner to C1 behind the proposal's back.
    await owner_db.execute(
        text("UPDATE learner_languages SET level = 'C1' WHERE user_id = :u"), {"u": learner.id}
    )
    await owner_db.commit()
    assert await _proposals(client) == []
    status = await owner_db.scalar(
        select(LevelProposal.status)
        .where(LevelProposal.id == proposal.id)
        .execution_options(populate_existing=True)
    )
    assert status == ProposalStatus.PENDING  # the read changed nothing
    language = await owner_db.scalar(
        select(LearnerLanguage).where(LearnerLanguage.user_id == learner.id)
    )
    assert language is not None
    await set_rls_context(owner_db, role="system")
    await expire_outdated_proposals(owner_db, learner.id, language)
    await owner_db.commit()
    status = await owner_db.scalar(
        select(LevelProposal.status)
        .where(LevelProposal.id == proposal.id)
        .execution_options(populate_existing=True)
    )
    assert status == ProposalStatus.EXPIRED
