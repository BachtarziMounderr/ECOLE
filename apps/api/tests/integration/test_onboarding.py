"""Phase 7: a learner's languages and paths, the adaptive placement test, "complete beginner",
and the platform library for autonomous learners (§19, §20, §22, §26, DEC-009, DEC-070)."""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.rls import set_rls_context
from app.modules.identity.models import UserRole
from app.modules.learning import placement_bank as bank
from app.modules.learning.models import (
    LearnerLanguage,
    LevelSource,
    PlacementSession,
    PlacementStatus,
)
from tests.factories import enroll, make_class, make_user
from tests.helpers import login, login_as
from tests.integration.test_content import _publishable_course, _school

LEARN = "/api/v1/learning"


def _right(item: dict[str, Any]) -> Any:
    """The correct learner answer for a served item, from the bank on the server side."""
    entry = bank.item(item["key"])
    assert entry is not None
    if entry.type in ("mcq", "listening_mcq"):
        return {"choice": entry.answer_key["correct_index"]}
    if entry.type == "fill_blank":
        return {"answers": [options[0] for options in entry.answer_key["answers"]]}
    if entry.type == "ordering":
        return {"sequence": [entry.prompt["items"][i] for i in entry.answer_key["order"]]}
    raise AssertionError(entry.type)


def _wrong(item: dict[str, Any]) -> Any:
    entry = bank.item(item["key"])
    assert entry is not None
    if entry.type in ("mcq", "listening_mcq"):
        return {"choice": (entry.answer_key["correct_index"] + 1) % len(entry.prompt["options"])}
    if entry.type == "fill_blank":
        return {"answers": ["zzz" for _ in entry.answer_key["answers"]]}
    return {"sequence": list(reversed(entry.prompt["items"]))}


async def _block(client: AsyncClient, test: dict[str, Any], good: bool) -> dict[str, Any]:
    answers = [
        {"key": item["key"], "answer": _right(item) if good else _wrong(item)}
        for item in test["items"]
    ]
    resp = await client.post(f"{LEARN}/placement/{test['id']}/answers", json={"answers": answers})
    assert resp.status_code == 200, resp.text
    return dict(resp.json())


async def _autonomous(client: AsyncClient, owner_db: AsyncSession) -> Any:
    learner = await make_user(owner_db, UserRole.STUDENT)
    await owner_db.commit()
    await login(client, learner.email)
    return learner


async def test_languages_and_complete_beginner(client: AsyncClient, owner_db: AsyncSession) -> None:
    await _autonomous(client, owner_db)
    start = (await client.get(f"{LEARN}/languages")).json()
    assert start["needs_onboarding"] is True and start["languages"] == []
    assert {lang["code"] for lang in start["available"]} == {"en", "de"}

    added = await client.post(f"{LEARN}/languages", json={"language_code": "en"})
    assert added.status_code == 201, added.text
    body = added.json()
    assert body["level"] is None and body["school_path"] == "unavailable"
    assert body["path_communication_enabled"] is True
    assert (
        await client.post(f"{LEARN}/languages", json={"language_code": "en"})
    ).status_code == 409
    unknown = await client.post(f"{LEARN}/languages", json={"language_code": "fr"})
    assert unknown.status_code == 422 and unknown.json()["code"] == "language_unavailable"
    no_path = await client.post(
        f"{LEARN}/languages",
        json={
            "language_code": "de",
            "path_school_enabled": False,
            "path_communication_enabled": False,
        },
    )
    assert no_path.status_code == 422
    assert (await client.get(f"{LEARN}/languages")).json()["needs_onboarding"] is True

    beginner = await client.post(
        f"{LEARN}/languages/en/placement", json={"mode": "complete_beginner"}
    )
    assert beginner.status_code == 201, beginner.text
    assert beginner.json()["result"] == {"level": "A1", "applied": True, "current_level": "A1"}
    state = (await client.get(f"{LEARN}/languages")).json()
    assert state["needs_onboarding"] is False
    assert state["languages"][0]["level_source"] == "complete_beginner"
    again = await client.post(f"{LEARN}/languages/en/placement", json={"mode": "complete_beginner"})
    assert again.status_code == 409 and again.json()["code"] == "level_already_set"

    patched = await client.patch(
        f"{LEARN}/languages/en", json={"path_communication_enabled": False}
    )
    assert patched.json()["path_communication_enabled"] is False
    refused = await client.patch(f"{LEARN}/languages/en", json={"path_school_enabled": False})
    assert refused.status_code == 422
    # Stopping a language keeps its level; adding it back resumes it.
    assert (await client.delete(f"{LEARN}/languages/en")).status_code == 204
    state = (await client.get(f"{LEARN}/languages")).json()
    assert state["languages"][0]["archived"] is True and state["needs_onboarding"] is True
    resumed = await client.post(f"{LEARN}/languages", json={"language_code": "en"})
    assert resumed.status_code == 201 and resumed.json()["level"] == "A1"


async def test_the_placement_test_adapts_and_sets_the_level(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    learner = await _autonomous(client, owner_db)
    await client.post(f"{LEARN}/languages", json={"language_code": "de"})
    started = await client.post(f"{LEARN}/languages/de/placement", json={"mode": "test"})
    assert started.status_code == 201, started.text
    test = started.json()
    assert test["block_number"] == 1 and len(test["items"]) == 5
    for item in test["items"]:  # keys never leave the server
        assert "answer_key" not in item and "correct_index" not in item["prompt"]
        assert bank.item(item["key"]).level == "A2"  # type: ignore[union-attr]
    resumed = await client.post(f"{LEARN}/languages/de/placement", json={"mode": "test"})
    assert resumed.status_code == 200 and resumed.json()["id"] == test["id"]
    assert [i["key"] for i in resumed.json()["items"]] == [i["key"] for i in test["items"]]

    second = await _block(client, test, good=True)  # A2 passed → B1
    assert second["status"] == "in_progress" and second["block_number"] == 2
    assert {bank.item(i["key"]).level for i in second["items"]} == {"B1"}  # type: ignore[union-attr]
    done = await _block(client, second, good=False)  # B1 failed, A2 passed → A2
    assert done["status"] == "completed" and done["items"] == []
    assert done["result"] == {"level": "A2", "applied": True, "current_level": "A2"}
    row = await owner_db.scalar(
        select(LearnerLanguage).where(
            LearnerLanguage.user_id == learner.id, LearnerLanguage.language_code == "de"
        )
    )
    assert row is not None and row.level == "A2" and row.level_source == LevelSource.PLACEMENT
    late = await client.post(
        f"{LEARN}/placement/{test['id']}/answers",
        json={"answers": [{"key": test["items"][0]["key"], "answer": {"choice": 0}}]},
    )
    assert late.status_code == 409 and late.json()["code"] == "placement_closed"


async def test_a_new_result_waits_for_the_learner(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await _autonomous(client, owner_db)
    await client.post(f"{LEARN}/languages", json={"language_code": "en"})
    await client.post(f"{LEARN}/languages/en/placement", json={"mode": "complete_beginner"})
    test = (await client.post(f"{LEARN}/languages/en/placement", json={"mode": "test"})).json()
    while test["status"] == "in_progress":  # everything right: A2 → B1 → B2 → C1
        test = await _block(client, test, good=True)
    assert test["result"] == {"level": "C1", "applied": False, "current_level": "A1"}
    listed = (await client.get(f"{LEARN}/languages")).json()["languages"][0]
    assert listed["level"] == "A1"
    assert listed["placement"] == {"id": test["id"], "status": "completed", "result_level": "C1"}
    accepted = await client.post(f"{LEARN}/placement/{test['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["level"] == "C1" and accepted.json()["placement"] is None
    assert (await client.post(f"{LEARN}/placement/{test['id']}/accept")).status_code == 409


async def test_answers_must_match_the_block(client: AsyncClient, owner_db: AsyncSession) -> None:
    await _autonomous(client, owner_db)
    await client.post(f"{LEARN}/languages", json={"language_code": "en"})
    test = (await client.post(f"{LEARN}/languages/en/placement", json={"mode": "test"})).json()
    foreign = await client.post(
        f"{LEARN}/placement/{test['id']}/answers",
        json={"answers": [{"key": "de-a2-1", "answer": {"choice": 1}}]},
    )
    assert foreign.status_code == 422
    # Unanswered or malformed answers count as wrong, never as a server error.
    blank = [{"key": item["key"], "answer": None} for item in test["items"]]
    blank[0]["answer"] = {"choice": "x"}
    graded = await client.post(f"{LEARN}/placement/{test['id']}/answers", json={"answers": blank})
    assert graded.status_code == 200 and graded.json()["block_number"] == 2  # A2 failed → A1
    test = graded.json()
    assert (await client.post(f"{LEARN}/placement/{test['id']}/abandon")).status_code == 204
    assert (await client.post(f"{LEARN}/placement/{test['id']}/abandon")).status_code == 409
    fresh = await client.post(f"{LEARN}/languages/en/placement", json={"mode": "test"})
    assert fresh.status_code == 201 and fresh.json()["id"] != test["id"]


async def test_another_learner_cannot_touch_a_test(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    await _autonomous(client, owner_db)
    await client.post(f"{LEARN}/languages", json={"language_code": "en"})
    test = (await client.post(f"{LEARN}/languages/en/placement", json={"mode": "test"})).json()
    await _autonomous(other_client, owner_db)
    base = f"{LEARN}/placement/{test['id']}"
    assert (await other_client.get(base)).status_code == 404
    answers = {"answers": [{"key": test["items"][0]["key"], "answer": {"choice": 0}}]}
    assert (await other_client.post(f"{base}/answers", json=answers)).status_code == 404
    assert (await other_client.post(f"{base}/abandon")).status_code == 404
    assert (await other_client.post(f"{base}/accept")).status_code == 404
    assert (
        await other_client.patch(f"{LEARN}/languages/en", json={"path_school_enabled": False})
    ).status_code == 404
    assert (await other_client.delete(f"{LEARN}/languages/en")).status_code == 404
    # Staff never use these endpoints (student only).
    school = await _school(owner_db, "École A")
    await login_as(other_client, owner_db, UserRole.TEACHER, school=school)
    assert (await other_client.get(f"{LEARN}/languages")).status_code == 403
    assert (await client.get(base)).status_code == 200


async def test_the_library_follows_language_and_level(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(other_client, owner_db, UserRole.SUPER_ADMIN)
    a2 = await _publishable_course(other_client, cefr_level="A2", title="Library A2")
    await _publishable_course(other_client, cefr_level="B1", title="Library B1")

    await _autonomous(client, owner_db)
    await client.post(f"{LEARN}/languages", json={"language_code": "en"})
    assert (await client.get(f"{LEARN}/courses")).json() == []  # no level yet
    await client.post(f"{LEARN}/languages/en/placement", json={"mode": "complete_beginner"})
    assert (await client.get(f"{LEARN}/courses")).json() == []  # A1: nothing in the library
    test = (await client.post(f"{LEARN}/languages/en/placement", json={"mode": "test"})).json()
    test = await _block(client, test, good=True)
    test = await _block(client, test, good=False)  # A2
    await client.post(f"{LEARN}/placement/{test['id']}/accept")
    language = (await client.get(f"{LEARN}/languages")).json()["languages"][0]
    assert language["school_path"] == "library" and language["library_course_count"] == 1

    courses = (await client.get(f"{LEARN}/courses")).json()
    assert [c["title"] for c in courses] == ["Library A2"]
    assert courses[0]["school_id"] is None and courses[0]["school_name"] == "Bibliothèque Lingua AI"
    lesson_id = a2["lesson"]["id"]
    assert (await client.get(f"{LEARN}/lessons/{lesson_id}")).status_code == 200
    started = await client.post(f"{LEARN}/lessons/{lesson_id}/assessment")
    assert started.status_code == 201, started.text

    # Parcours 1 switched off for English: the library disappears.
    await client.patch(f"{LEARN}/languages/en", json={"path_school_enabled": False})
    assert (await client.get(f"{LEARN}/courses")).json() == []
    assert (await client.get(f"{LEARN}/lessons/{lesson_id}")).status_code == 404


async def test_a_school_student_follows_the_school_not_the_library(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(other_client, owner_db, UserRole.SUPER_ADMIN)
    await _publishable_course(other_client, cefr_level="B1", title="Library B1")
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)  # en B1
    learner = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, cls, learner)
    owner_db.add(
        LearnerLanguage(
            user_id=learner.id,
            language_code="en",
            level="B1",
            level_source=LevelSource.SCHOOL,
        )
    )
    await owner_db.commit()
    await login(client, learner.email)
    state = (await client.get(f"{LEARN}/languages")).json()
    assert state["needs_onboarding"] is False
    english = state["languages"][0]
    assert english["school_path"] == "school" and english["managed_by_school"] is True
    assert (await client.get(f"{LEARN}/courses")).json() == []  # no library in a school
    refused = await client.delete(f"{LEARN}/languages/en")
    assert refused.status_code == 409 and refused.json()["code"] == "managed_by_school"


async def test_placement_thresholds_are_platform_settings(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    current = (await client.get("/api/v1/platform/settings")).json()
    assert current["placement_up_threshold"] == 70 and current["placement_down_threshold"] == 50
    bad = await client.patch("/api/v1/platform/settings", json={"placement_down_threshold": 80})
    assert bad.status_code == 422
    ok = await client.patch("/api/v1/platform/settings", json={"placement_up_threshold": 80})
    assert ok.status_code == 200 and ok.json()["placement_up_threshold"] == 80


async def test_rls_library_and_placement_rows(
    client: AsyncClient, app_engine: AsyncEngine, owner_db: AsyncSession
) -> None:
    """Even with raw queries: an autonomous learner reads only the published global courses of
    their own language and level; a school student none; placement tests stay with their owner."""
    await login_as(client, owner_db, UserRole.SUPER_ADMIN)
    await _publishable_course(client, cefr_level="A2", title="Library A2")
    await _publishable_course(client, cefr_level="B1", title="Library B1")
    alone = await make_user(owner_db, UserRole.STUDENT)
    other = await make_user(owner_db, UserRole.STUDENT)
    school = await _school(owner_db, "École A")
    pupil = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, await make_class(owner_db, school), pupil)
    for user in (alone, pupil):
        owner_db.add(
            LearnerLanguage(
                user_id=user.id, language_code="en", level="A2", level_source=LevelSource.SCHOOL
            )
        )
    owner_db.add(
        PlacementSession(
            user_id=alone.id,
            language_code="en",
            status=PlacementStatus.IN_PROGRESS,
            bank_version=bank.BANK_VERSION,
            current_level="A2",
            block_keys=[],
            results={},
            answers=[],
            applied=False,
        )
    )
    await owner_db.commit()
    titles = text("SELECT title FROM courses ORDER BY title")
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, role="student", user_id=alone.id)
        assert (await s.scalars(titles)).all() == ["Library A2"]
        assert (await s.scalar(text("SELECT count(*) FROM placement_sessions"))) == 1
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, role="student", user_id=pupil.id, student_school_ids=(school.id,))
        assert (await s.scalars(titles)).all() == []
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, role="student", user_id=other.id)
        assert (await s.scalars(titles)).all() == []
        assert (await s.scalar(text("SELECT count(*) FROM placement_sessions"))) == 0
        hijack = await s.execute(text("UPDATE placement_sessions SET applied = true"))
        assert hijack.rowcount == 0  # type: ignore[attr-defined]
