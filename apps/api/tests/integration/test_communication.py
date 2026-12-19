"""Parcours 2 (Phase 10): situations, conversations with the mock AI, validated corrections
feeding the memory, the bridge P1 -> P2, score, quotas, failures, deletion, purge, and
isolation (IDOR + RLS, staff never see conversations: DEC-007)."""

import uuid
from collections.abc import AsyncIterator
from datetime import date, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.core.rls import set_rls_context
from app.integrations.llm import gateway, mock
from app.modules.communication import service
from app.modules.communication.models import Conversation, ConversationMessage
from app.modules.content.models import ContentScope, Notion, NotionKind
from app.modules.identity.models import User, UserRole
from app.modules.learning.models import LearnerLanguage, LevelSource
from app.modules.memory import engine
from app.modules.memory.models import (
    LearnerErrorStat,
    LearnerNotion,
    LearningPath,
    ReviewEvent,
    SourceType,
)
from app.modules.platform.models import AIUsage, PlatformSetting
from app.seeds.situations import ensure_situations
from tests.factories import make_school, make_user
from tests.helpers import login

COM = "/api/v1/communication"
MEM = "/api/v1/memory"
ERRORS = "Yesterday I go to the market and I buyed apples."
GOOD = "I visited my grandmother in Oran."
TOUCHED_SETTINGS = ("ai_daily_messages_per_user", "ai_enabled", "ai_monthly_budget_micros")


@pytest.fixture(autouse=True)
async def _library(owner_db: AsyncSession) -> AsyncIterator[list[tuple[str, Any]]]:
    await ensure_situations(owner_db)
    await owner_db.commit()
    jobs: list[tuple[str, Any]] = []
    yield jobs
    await owner_db.execute(delete(PlatformSetting).where(PlatformSetting.key.in_(TOUCHED_SETTINGS)))
    await owner_db.commit()


@pytest.fixture(autouse=True)
def _queue(monkeypatch: pytest.MonkeyPatch, _library: list[tuple[str, Any]]) -> None:
    async def fake_enqueue(function: str, *args: Any) -> None:
        _library.append((function, *args))

    monkeypatch.setattr("app.modules.communication.router.enqueue", fake_enqueue)


async def _setting(db: AsyncSession, key: str, value: Any) -> None:
    row = await db.get(PlatformSetting, key)
    if row is None:
        db.add(PlatformSetting(key=key, value=value))
    else:
        row.value = value
    await db.commit()


async def _learner(
    db: AsyncSession, level: str | None = "B1", *, enabled: bool = True, code: str = "en"
) -> User:
    user = await make_user(db, UserRole.STUDENT)
    db.add(
        LearnerLanguage(
            id=uuid7(),
            user_id=user.id,
            language_code=code,
            level=level,
            level_source=LevelSource.PLACEMENT if level else None,
            path_communication_enabled=enabled,
        )
    )
    await db.commit()
    return user


async def _situation_id(client: AsyncClient, slug: str = "weekend-story") -> str:
    overview = (await client.get(f"{COM}/en")).json()
    return next(s["id"] for s in overview["situations"] if s["slug"] == slug)


async def _start(client: AsyncClient, slug: str = "weekend-story") -> dict[str, Any]:
    resp = await client.post(
        f"{COM}/en/conversations", json={"situation_id": await _situation_id(client, slug)}
    )
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


async def _say(client: AsyncClient, conv: str, content: str, cid: str | None = None) -> Any:
    return await client.post(
        f"{COM}/conversations/{conv}/messages",
        json={"client_id": cid or str(uuid.uuid4()), "content": content},
    )


async def test_overview_lists_the_situations_of_the_level(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    learner = await _learner(owner_db, "A1")
    await login(client, learner.email)
    body = (await client.get(f"{COM}/en")).json()
    slugs = {s["slug"] for s in body["situations"]}
    assert "introduce-yourself" in slugs
    assert "job-interview" not in slugs  # B1 and above
    assert body["level"] == "A1"
    assert body["ai_available"] is True
    assert body["quota"]["used"] == 0
    assert body["recommendation"]["reason"] == "level"
    assert body["active_conversation_id"] is None
    assert (await client.get(f"{COM}/de")).status_code == 404  # not one of their languages


async def test_a_conversation_end_to_end(client: AsyncClient, owner_db: AsyncSession) -> None:
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    assert conv["status"] == "active"
    assert conv["tts_rate"] == 1.0
    opening = conv["messages"]
    assert [m["role"] for m in opening] == ["assistant"]
    assert opening[0]["new_expressions"][0]["text"] == "How about you?"

    cid = str(uuid.uuid4())
    turn = await _say(client, conv["id"], ERRORS, cid)
    assert turn.status_code == 200, turn.text
    out = turn.json()
    assert out["duplicate"] is False
    feedback = out["user_message"]["feedback"]
    assert {(f["original_span"], f["correction"]) for f in feedback} == {
        ("buyed", "bought"),
        ("Yesterday I go", "yesterday I went"),
    }
    assert out["user_message"]["evaluable"] is True
    assert out["assistant_message"]["content"]

    # A retried send is answered from what is stored: no second turn, no second charge.
    again = (await _say(client, conv["id"], ERRORS, cid)).json()
    assert again["duplicate"] is True
    assert again["user_message"]["id"] == out["user_message"]["id"]
    count = await owner_db.scalar(
        select(func.count())
        .select_from(ConversationMessage)
        .where(ConversationMessage.conversation_id == uuid.UUID(conv["id"]))
    )
    assert count == 3

    assert (await _say(client, conv["id"], GOOD)).json()["user_message"]["feedback"][0][
        "category"
    ] == "correct"
    assert (await _say(client, conv["id"], "Bonjour")).json()["user_message"]["evaluable"] is False

    # The errors became personal notions to review, path communication.
    cards = (await client.get(f"{MEM}/en/notions")).json()["items"]
    fronts = {c["front"] for c in cards}
    assert {"bought", "yesterday I went"} <= fronts
    assert all(c["personal"] for c in cards)
    stats = (await owner_db.scalars(select(LearnerErrorStat))).all()
    assert {s.path for s in stats} == {"communication"}
    assert len(stats) == 2

    ended = (await client.post(f"{COM}/conversations/{conv['id']}/end")).json()
    assert ended["status"] == "completed"
    result = ended["result"]
    assert result["score"] == 50.0  # 1 of 2 evaluable productions without error (DEC-022)
    assert result["counts_for_level"] is False
    assert "4 productions" in result["summary_fr"]
    assert {n["front"] for n in result["notions_to_review"]} >= {"bought", "yesterday I went"}
    assert (await _say(client, conv["id"], GOOD)).status_code == 409

    usage = (await owner_db.scalars(select(AIUsage))).all()
    assert {u.feature.value for u in usage} == {"conversation"}
    assert all(u.school_id is None for u in usage)  # charged to the platform
    history = (await client.get(f"{COM}/en/conversations")).json()
    assert history[0]["id"] == conv["id"]
    assert history[0]["situation_title"] == "Raconter son week-end"


async def test_memorize_an_expression(client: AsyncClient, owner_db: AsyncSession) -> None:
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    message = conv["messages"][0]["id"]
    url = f"{COM}/conversations/{conv['id']}/messages/{message}/expressions"
    first = await client.post(f"{url}/0/memorize")
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True
    assert (await client.post(f"{url}/0/memorize")).json()["created"] is False
    assert (await client.post(f"{url}/3/memorize")).status_code == 404
    detail = (await client.get(f"{COM}/conversations/{conv['id']}")).json()
    assert detail["messages"][0]["new_expressions"][0]["memorized"] is True
    cards = (await client.get(f"{MEM}/en/notions")).json()["items"]
    assert [c["front"] for c in cards] == ["How about you?"]


async def test_the_bridge_targets_school_notions(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """DEC-028: a notion met at school recently is a target; using it in the conversation
    gives it an SRS event (source conversation) when the conversation ends."""
    learner = await _learner(owner_db)
    notion = Notion(
        id=uuid7(),
        language_code="en",
        kind=NotionKind.GRAMMAR_RULE,
        normalized_key="go / went",
        scope=ContentScope.GLOBAL,
        front="go / went",
        back="past simple of go",
        examples=[],
        base_difficulty=3,
    )
    owner_db.add(notion)
    await owner_db.flush()
    row = await engine.meet(
        owner_db,
        learner.id,
        notion,
        engine.Encounter(SourceType.LESSON, uuid7(), LearningPath.SCHOOL, None, "Past simple"),
    )
    row.status = row.status.__class__("learning")
    await owner_db.commit()
    await login(client, learner.email)
    rec = (await client.get(f"{COM}/en")).json()["recommendation"]
    assert rec["reason"] == "bridge"
    assert [t["front"] for t in rec["targets"]] == ["go / went"]
    conv = await _start(client, rec["situation"]["slug"])
    assert [t["front"] for t in conv["targets"]] == ["go / went"]
    await _say(client, conv["id"], "I went to the cinema with friends.")
    detail = (await client.get(f"{COM}/conversations/{conv['id']}")).json()
    assert detail["targets"][0]["usage"] == "correct"
    await client.post(f"{COM}/conversations/{conv['id']}/end")
    events = (
        await owner_db.scalars(select(ReviewEvent).where(ReviewEvent.learner_notion_id == row.id))
    ).all()
    assert [(e.source.value, e.signal) for e in events] == [("conversation", "correct")]


async def test_path_disabled_and_level_required(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    off = await _learner(owner_db, enabled=False)
    await login(client, off.email)
    sid = await _situation_id(client)
    resp = await client.post(f"{COM}/en/conversations", json={"situation_id": sid})
    assert resp.status_code == 409
    assert resp.json()["code"] == "path_disabled"
    beginner = await _learner(owner_db, None)
    await login(other_client, beginner.email)
    resp = await other_client.post(f"{COM}/en/conversations", json={"situation_id": sid})
    assert resp.json()["code"] == "level_required"


async def test_daily_quota_is_shared_and_explicit(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await _setting(owner_db, "ai_daily_messages_per_user", 2)
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)  # 1
    assert (await _say(client, conv["id"], GOOD)).status_code == 200  # 2
    refused = await _say(client, conv["id"], GOOD)
    assert refused.status_code == 429
    assert refused.json()["code"] == "quota_exceeded"
    assert "Retry-After" in refused.headers
    quota = (await client.get(f"{COM}/en")).json()["quota"]
    assert quota == {"limit": 2, "used": 2, "resets_at": quota["resets_at"]}
    assert quota["resets_at"] is not None


async def test_ai_failure_stores_nothing_and_refunds(
    client: AsyncClient, owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    monkeypatch.setattr(mock, "SCENARIO", "unavailable")
    monkeypatch.setattr(gateway, "RETRY_BACKOFF_SECONDS", 0)
    resp = await _say(client, conv["id"], GOOD)
    assert resp.status_code == 503
    assert resp.json()["code"] == "ai_unavailable"
    detail = (await client.get(f"{COM}/conversations/{conv['id']}")).json()
    assert len(detail["messages"]) == 1
    assert detail["user_turns"] == 0
    assert (await client.get(f"{COM}/en")).json()["quota"]["used"] == 1  # the opening only
    failed = await owner_db.scalar(
        select(func.count()).select_from(AIUsage).where(AIUsage.status != "ok")
    )
    assert failed and failed > 0


async def test_invalid_ai_output_is_not_refunded(
    client: AsyncClient, owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Security review: a learner pushing the model into invalid output (billed calls) must
    not get free, unlimited turns."""
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    monkeypatch.setattr(mock, "SCENARIO", "invalid_json")
    resp = await _say(client, conv["id"], GOOD)
    assert resp.status_code == 503
    assert (await client.get(f"{COM}/en")).json()["quota"]["used"] == 2


async def test_parallel_turns_of_a_learner_are_refused(
    client: AsyncClient, owner_db: AsyncSession, app_engine: Any
) -> None:
    """Security review (Phase 11): a learner's parallel requests do not each hold a pooled
    connection waiting for the previous one: they are refused at once."""
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(session, role="student", user_id=learner.id)
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": f"conversation:{learner.id}"},
        )
        busy = await _say(client, conv["id"], GOOD)
        assert busy.status_code == 409 and busy.json()["code"] == "turn_in_progress"
    assert (await _say(client, conv["id"], GOOD)).status_code == 200


async def test_ai_switched_off(client: AsyncClient, owner_db: AsyncSession) -> None:
    await _setting(owner_db, "ai_enabled", False)
    learner = await _learner(owner_db)
    await login(client, learner.email)
    overview = (await client.get(f"{COM}/en")).json()
    assert overview["ai_available"] is False
    assert overview["ai_unavailable_reason"] == "ai_disabled"
    resp = await client.post(
        f"{COM}/en/conversations", json={"situation_id": overview["situations"][0]["id"]}
    )
    assert resp.status_code == 503


async def test_starting_again_closes_the_previous_conversation(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    learner = await _learner(owner_db)
    await login(client, learner.email)
    first = await _start(client)
    await _say(client, first["id"], GOOD)
    second = await _start(client, "future-plans")
    assert (await client.get(f"{COM}/en")).json()["active_conversation_id"] == second["id"]
    old = (await client.get(f"{COM}/conversations/{first['id']}")).json()
    assert old["status"] == "completed"
    third = await _start(client, "daily-habits")
    assert (await client.get(f"{COM}/conversations/{second['id']}")).json()[
        "status"
    ] == "abandoned"  # never answered
    assert third["status"] == "active"


async def test_personal_data_notice(client: AsyncClient, owner_db: AsyncSession) -> None:
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    out = (await _say(client, conv["id"], "My phone number is 0555 12 34 56")).json()
    assert out["assistant_message"]["notice"]


async def test_delete_keeps_the_notions(client: AsyncClient, owner_db: AsyncSession) -> None:
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    await _say(client, conv["id"], ERRORS)
    assert (await client.delete(f"{COM}/conversations/{conv['id']}")).status_code == 204
    assert (await client.get(f"{COM}/conversations/{conv['id']}")).status_code == 404
    assert await owner_db.scalar(select(func.count()).select_from(ConversationMessage)) == 0
    assert await owner_db.scalar(text("SELECT count(*) FROM message_feedback")) == 0
    cards = (await client.get(f"{MEM}/en/notions")).json()["items"]
    assert len(cards) == 2


async def test_long_conversations_are_summarised(
    client: AsyncClient, owner_db: AsyncSession, _library: list[tuple[str, Any]]
) -> None:
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    for i in range(12):
        assert (await _say(client, conv["id"], f"{GOOD} Number {i}.")).status_code == 200
    assert ("summarize_conversation", conv["id"]) in _library
    factory = async_sessionmaker(owner_db.bind, expire_on_commit=False)
    await _setting(owner_db, "ai_enabled", False)
    async with factory() as session, session.begin():
        await set_rls_context(session, role="system")
        # AI switched off: the summary waits instead of calling the provider.
        assert await service.summarize(session, uuid.UUID(conv["id"])) == "skipped"
    await _setting(owner_db, "ai_enabled", True)
    async with factory() as session, session.begin():
        await set_rls_context(session, role="system")
        assert await service.summarize(session, uuid.UUID(conv["id"])) == "ok"
    row = await owner_db.get(Conversation, uuid.UUID(conv["id"]), populate_existing=True)
    assert row is not None and row.summary and row.summarized_messages == 25 - 16
    # The next turn sends the summary plus the last 8 turns only.
    assert (await _say(client, conv["id"], GOOD)).status_code == 200


async def test_purge_after_retention(client: AsyncClient, owner_db: AsyncSession) -> None:
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    await _say(client, conv["id"], ERRORS)
    row = await owner_db.get(Conversation, uuid.UUID(conv["id"]))
    assert row is not None
    assert row.purge_after > date.today() + timedelta(days=360)
    row.purge_after = utcnow().date() - timedelta(days=1)
    await owner_db.commit()
    factory = async_sessionmaker(owner_db.bind, expire_on_commit=False)
    async with factory() as session, session.begin():
        assert await service.purge(session, utcnow().date()) == 3
    detail = (await client.get(f"{COM}/conversations/{conv['id']}")).json()
    assert detail["messages"] == []
    assert detail["user_turns"] == 1  # the statistics stay


async def test_isolation(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession, app_engine: Any
) -> None:
    school = await make_school(owner_db)
    learner = await _learner(owner_db)
    await login(client, learner.email)
    conv = await _start(client)
    await _say(client, conv["id"], ERRORS)
    message = conv["messages"][0]["id"]

    intruder = await _learner(owner_db)
    await login(other_client, intruder.email)
    base = f"{COM}/conversations/{conv['id']}"
    assert (await other_client.get(base)).status_code == 404
    assert (await _say(other_client, conv["id"], GOOD)).status_code == 404
    assert (await other_client.post(f"{base}/end")).status_code == 404
    assert (await other_client.delete(base)).status_code == 404
    memorize = f"{base}/messages/{message}/expressions/0/memorize"
    assert (await other_client.post(memorize)).status_code == 404
    assert (await other_client.get(f"{COM}/en/conversations")).json() == []

    teacher = await make_user(owner_db, UserRole.TEACHER, school=school)
    await login(other_client, teacher.email)
    assert (await other_client.get(base)).status_code == 403
    assert (await other_client.get(f"{COM}/en")).status_code == 403

    for role, uid in (("student", intruder.id), ("teacher", teacher.id)):
        async with AsyncSession(app_engine) as session, session.begin():
            await set_rls_context(session, role=role, user_id=uid, school_id=None)
            for table in (
                "conversations",
                "conversation_messages",
                "message_feedback",
                "learner_error_stats",
            ):
                count = await session.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
                assert count == 0, table
            # Situations are readable (global library), never writable.
            assert (await session.scalar(text("SELECT count(*) FROM situations")) or 0) > 0
            assert (
                await session.execute(text("UPDATE situations SET is_active = false"))
            ).rowcount == 0  # type: ignore[attr-defined]
    rows = await owner_db.scalar(
        select(func.count()).select_from(LearnerNotion).where(LearnerNotion.user_id == learner.id)
    )
    assert rows == 2


async def test_platform_manages_situations_budgets_and_sees_usage(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    from tests.helpers import login_as

    learner = await _learner(owner_db)
    await login(other_client, learner.email)
    conv = await _start(other_client)
    await _say(other_client, conv["id"], GOOD)

    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    listed = (await client.get("/api/v1/platform/situations")).json()
    assert len(listed) == 20
    weekend = next(s for s in listed if s["slug"] == "weekend-story")
    assert weekend["conversations"] == 1
    new = await client.post(
        "/api/v1/platform/situations",
        json={
            "slug": "at-the-doctor",
            "category": "daily_life",
            "title_fr": "Chez le médecin",
            "objective_fr": "Expliquer où tu as mal.",
            "scenario": "You are a doctor. Ask the learner what is wrong and since when.",
            "min_level": "A2",
            "max_level": "B2",
            "keywords": ["hurt", "since", " hurt "],
        },
    )
    assert new.status_code == 201, new.text
    assert new.json()["keywords"] == ["hurt", "since"]
    dup = await client.post("/api/v1/platform/situations", json={**new.json(), "slug": "x"})
    assert dup.status_code == 422  # unknown fields (id, conversations) are refused
    bad = await client.patch(
        f"/api/v1/platform/situations/{weekend['id']}", json={"min_level": "C2"}
    )
    assert bad.status_code == 422
    nulls = await client.patch(
        f"/api/v1/platform/situations/{weekend['id']}", json={"min_level": None}
    )
    assert nulls.status_code == 200 and nulls.json()["min_level"] == weekend["min_level"]
    off = await client.patch(
        f"/api/v1/platform/situations/{weekend['id']}", json={"is_active": False}
    )
    assert off.json()["is_active"] is False
    slugs = {s["slug"] for s in (await other_client.get(f"{COM}/en")).json()["situations"]}
    assert "weekend-story" not in slugs and "at-the-doctor" in slugs

    usage = (await client.get("/api/v1/platform/ai/usage")).json()
    assert usage["total_calls"] == 2
    assert usage["features"][0]["feature"] == "conversation"
    assert usage["schools"][0]["school_id"] is None

    ai = await client.patch("/api/v1/platform/ai", json={"monthly_budget_usd": 25})
    assert ai.json()["monthly_budget_usd"] == 25
    school = await make_school(owner_db)
    put = await client.put(
        f"/api/v1/platform/schools/{school.id}/ai-budget", json={"monthly_budget_usd": 5}
    )
    assert put.status_code == 200
    await owner_db.refresh(school)
    assert school.settings["ai_monthly_budget_micros"] == 5_000_000
    assert (await client.patch("/api/v1/platform/ai", json={"ai_enabled": False})).json()[
        "ai_enabled"
    ] is False
    refused = await _say(other_client, conv["id"], GOOD)
    assert refused.json()["code"] == "ai_disabled"
    # Learners and staff never reach these routes.
    assert (await other_client.get("/api/v1/platform/ai/usage")).status_code == 403


async def test_platform_budget_exhausted_blocks_conversations(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await _setting(owner_db, "ai_monthly_budget_micros", 1)
    from app.core.redis import get_redis

    await get_redis().set(f"ai_spend:{utcnow():%Y%m}:platform", 5)
    learner = await _learner(owner_db)
    await login(client, learner.email)
    overview = (await client.get(f"{COM}/en")).json()
    assert overview["ai_unavailable_reason"] == "ai_budget_exhausted"
