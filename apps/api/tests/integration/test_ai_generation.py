"""AI drafts (REQ-CNT-014, 015; DEC-026). MockProvider only: never a paid call."""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.llm import gateway, mock
from app.modules.content.documents import extract_document_text
from app.modules.content.generation import run_ai_generation
from app.modules.identity.models import UserRole
from app.modules.platform.models import AIUsage
from tests.factories import make_user
from tests.helpers import login
from tests.integration.test_content import API, _course, _school, _teacher
from tests.pdfs import make_pdf

LESSON_TEXT = (
    "Every morning, Sarah walks to the station with her brother. "
    "They usually take the train at eight o'clock. "
    "On Saturdays the family visits the market near the river. "
    "Her grandmother sells vegetables and fresh bread there."
)


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    jobs: list[tuple[str, ...]] = []

    async def fake_enqueue(function: str, *args: str) -> None:
        jobs.append((function, *args))

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)
    monkeypatch.setattr(gateway, "RETRY_BACKOFF_SECONDS", 0)
    return jobs


@pytest.fixture
async def setting(owner_db: AsyncSession) -> AsyncIterator[Any]:
    """platform_settings survives the per-test cleanup: restore what a test changes."""
    changed: dict[str, str | None] = {}
    upsert = text(
        "INSERT INTO platform_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value"
    )

    async def set_value(key: str, value: str) -> None:
        old = await owner_db.scalar(
            text("SELECT value::text FROM platform_settings WHERE key = :k"), {"k": key}
        )
        changed.setdefault(key, old)
        await owner_db.execute(upsert, {"k": key, "v": value})
        await owner_db.commit()

    yield set_value
    for key, old in changed.items():
        if old is None:
            await owner_db.execute(text("DELETE FROM platform_settings WHERE key = :k"), {"k": key})
        else:
            await owner_db.execute(upsert, {"k": key, "v": old})
    await owner_db.commit()


async def _lesson_with_text(client: AsyncClient, body: str = LESSON_TEXT) -> dict[str, Any]:
    course = await _course(client)
    lesson = (
        await client.post(
            f"{API}/courses/{course['id']}/lessons",
            json={"title": "Daily routines", "objective": "Talk about habits"},
        )
    ).json()
    await client.post(
        f"{API}/lessons/{lesson['id']}/blocks", json={"kind": "text", "body": {"text": body}}
    )
    return {"course": course, **lesson}


def _request(**extra: Any) -> dict[str, Any]:
    return {
        "kind": "exercises",
        "source": "lesson_text",
        "params": {"count": 3, "types": ["mcq", "fill_blank"], "usage": "assessment"},
        **extra,
    }


async def _teacher_client(client: AsyncClient, owner_db: AsyncSession) -> Any:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    return school, teacher


async def test_drafts_from_the_lesson_text(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, ...]]
) -> None:
    await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client)

    resp = await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=_request())
    assert resp.status_code == 202, resp.text
    job = resp.json()
    assert job["status"] == "queued" and job["prompt_version"] == "v1"
    assert queued == [("run_ai_generation", job["id"])]

    assert await run_ai_generation({}, job["id"]) == "succeeded"
    done = (await client.get(f"{API}/ai-jobs/{job['id']}")).json()
    assert done["status"] == "succeeded"
    created = done["result_summary"]["created_exercise_ids"]
    assert len(created) == 3 and done["result_summary"]["created_notion_ids"]

    detail = (await client.get(f"{API}/lessons/{lesson['id']}")).json()
    drafts = [e for e in detail["exercises"] if e["id"] in created]
    assert {e["origin"] for e in drafts} == {"ai_generated"}
    assert {e["review_status"] for e in drafts} == {"draft"}  # DEC-026: never published by the AI
    assert {e["usage"] for e in drafts} == {"assessment"}
    assert all(e["source_excerpt"] and e["source_excerpt"] in LESSON_TEXT for e in drafts)
    assert all(e["notions"] for e in drafts)

    # Drafts do not make the course publishable; the teacher's review does.
    refused = await client.post(f"{API}/courses/{lesson['course']['id']}/publish")
    assert refused.status_code == 409
    published = await client.post(
        f"{API}/lessons/{lesson['id']}/exercises/publish", json={"exercise_ids": created}
    )
    assert published.status_code == 200
    assert (await client.post(f"{API}/courses/{lesson['course']['id']}/publish")).status_code == 200

    jobs = (await client.get(f"{API}/ai-jobs", params={"lesson_id": lesson["id"]})).json()
    assert [j["id"] for j in jobs] == [job["id"]]
    usage = (await owner_db.execute(select(AIUsage))).scalars().all()
    assert [(u.feature.value, u.provider, u.status.value) for u in usage] == [
        ("generation", "mock", "ok")
    ]


async def test_flashcards_and_notions(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, ...]]
) -> None:
    await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client)
    cards = (
        await client.post(
            f"{API}/lessons/{lesson['id']}/ai-jobs",
            json={"kind": "flashcards", "source": "lesson_text", "params": {"count": 2}},
        )
    ).json()
    await run_ai_generation({}, cards["id"])
    summary = (await client.get(f"{API}/ai-jobs/{cards['id']}")).json()["result_summary"]
    assert len(summary["created_exercise_ids"]) == 2
    exercises = (await client.get(f"{API}/lessons/{lesson['id']}")).json()["exercises"]
    assert {e["type"] for e in exercises} == {"flashcard"}

    only_notions = (
        await client.post(
            f"{API}/lessons/{lesson['id']}/ai-jobs",
            json={"kind": "notions", "source": "lesson_text", "params": {"count": 3}},
        )
    ).json()
    await run_ai_generation({}, only_notions["id"])
    result = (await client.get(f"{API}/ai-jobs/{only_notions['id']}")).json()["result_summary"]
    assert result["created_exercise_ids"] == []
    # Same words as the flashcards: the existing notions are reused, not duplicated.
    assert len(result["created_notion_ids"]) <= 1


async def test_drafts_from_a_pdf(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, ...]]
) -> None:
    await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client, "Short.")
    doc = (
        await client.post(
            f"{API}/documents",
            files={"file": ("unit.pdf", make_pdf([LESSON_TEXT]), "application/pdf")},
        )
    ).json()
    request = _request(source="document", document_id=doc["id"])
    pending = await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=request)
    assert pending.status_code == 409 and pending.json()["code"] == "extraction_pending"
    await extract_document_text({}, doc["id"])

    resp = await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=request)
    assert resp.status_code == 202 and resp.json()["source_document_id"] == doc["id"]
    assert await run_ai_generation({}, resp.json()["id"]) == "succeeded"
    summary = (await client.get(f"{API}/ai-jobs/{resp.json()['id']}")).json()["result_summary"]
    assert len(summary["created_exercise_ids"]) == 3

    scanned = (
        await client.post(
            f"{API}/documents", files={"file": ("scan.pdf", make_pdf(["", ""]), "application/pdf")}
        )
    ).json()
    await extract_document_text({}, scanned["id"])
    no_text = await client.post(
        f"{API}/lessons/{lesson['id']}/ai-jobs",
        json=_request(source="document", document_id=scanned["id"]),
    )
    assert no_text.status_code == 409 and no_text.json()["code"] == "no_text"

    too_short = await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=_request())
    assert too_short.status_code == 409 and too_short.json()["code"] == "source_too_short"


@pytest.mark.parametrize(
    ("scenario", "outcome", "error_code", "calls"),
    [
        ("unavailable", "failed", "provider_unavailable", ["error", "error", "error"]),
        ("timeout", "failed", "provider_timeout", ["timeout", "timeout", "timeout"]),
        ("invalid_json", "failed", "invalid_output", ["ok", "ok"]),
        ("invalid_once", "succeeded", None, ["ok", "ok"]),
    ],
)
async def test_provider_failures_are_reported(
    client: AsyncClient,
    owner_db: AsyncSession,
    queued: list[tuple[str, ...]],
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
    outcome: str,
    error_code: str | None,
    calls: list[str],
) -> None:
    await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client)
    job = (await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=_request())).json()
    monkeypatch.setattr(mock, "SCENARIO", scenario)
    assert await run_ai_generation({}, job["id"]) == outcome
    after = (await client.get(f"{API}/ai-jobs/{job['id']}")).json()
    assert after["status"] == outcome and after["error_code"] == error_code
    statuses = (
        await owner_db.execute(select(AIUsage.status).order_by(AIUsage.created_at))
    ).scalars()
    assert [s.value for s in statuses] == calls
    assert await run_ai_generation({}, job["id"]) == "skipped"  # never runs twice


async def test_unanchored_drafts_are_rejected(
    client: AsyncClient,
    owner_db: AsyncSession,
    queued: list[tuple[str, ...]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client)
    job = (await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=_request())).json()
    monkeypatch.setattr(mock, "SCENARIO", "unanchored")
    assert await run_ai_generation({}, job["id"]) == "succeeded"
    summary = (await client.get(f"{API}/ai-jobs/{job['id']}")).json()["result_summary"]
    assert summary["created_exercise_ids"] == []
    assert {r["reason"] for r in summary["rejected_items"]} == {"not_anchored"}


async def test_idempotency_key_returns_the_same_job(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, ...]]
) -> None:
    await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client)
    url = f"{API}/lessons/{lesson['id']}/ai-jobs"
    first = await client.post(url, json=_request(), headers={"Idempotency-Key": "gen-1"})
    again = await client.post(url, json=_request(), headers={"Idempotency-Key": "gen-1"})
    assert first.json()["id"] == again.json()["id"] and len(queued) == 1


async def test_platform_switch_and_school_quota(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, ...]], setting: Any
) -> None:
    await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client)
    url = f"{API}/lessons/{lesson['id']}/ai-jobs"

    await setting("ai_enabled", "false")
    disabled = await client.post(url, json=_request())
    assert disabled.status_code == 503 and disabled.json()["code"] == "ai_disabled"

    await setting("ai_enabled", "true")
    await setting("ai_generation_jobs_per_school_per_day", "1")
    assert (await client.post(url, json=_request())).status_code == 202
    assert (await client.post(url, json=_request())).status_code == 429


async def test_jobs_stay_within_their_school(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, ...]]
) -> None:
    school_a, _ = await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client)
    job = (await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=_request())).json()

    colleague = await _teacher(owner_db, school_a)
    admin_a = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_a)
    school_b = await _school(owner_db, "École B")
    admin_b = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_b)

    await login(client, admin_a.email)
    assert (await client.get(f"{API}/ai-jobs/{job['id']}")).status_code == 200
    for user in (colleague, admin_b):
        await login(client, user.email)
        assert (await client.get(f"{API}/ai-jobs/{job['id']}")).status_code == 404
        assert (
            await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=_request())
        ).status_code == 404
    count = await owner_db.scalar(select(func.count()).select_from(AIUsage))
    assert count == 0  # nothing ran


async def test_nothing_personal_is_sent_to_the_provider(
    client: AsyncClient,
    owner_db: AsyncSession,
    queued: list[tuple[str, ...]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-AI-010: a pseudonymous id only; no e-mail, name, school or internal id."""
    school, teacher = await _teacher_client(client, owner_db)
    lesson = await _lesson_with_text(client)
    job = (await client.post(f"{API}/lessons/{lesson['id']}/ai-jobs", json=_request())).json()
    sent: list[Any] = []
    original = mock.MockProvider.complete

    async def spy(self: mock.MockProvider, request: Any, model: str) -> Any:
        sent.append(request)
        return await original(self, request, model)

    monkeypatch.setattr(mock.MockProvider, "complete", spy)
    assert await run_ai_generation({}, job["id"]) == "succeeded"
    payload = sent[0].model_dump_json()
    for secret in (
        teacher.email,
        teacher.last_name,
        school.name,
        str(teacher.id),
        str(school.id),
        lesson["course"]["id"],
    ):
        assert secret not in payload, secret
    pseudonym = sent[0].metadata["pseudonymous_user_id"]
    assert len(pseudonym) == 16 and pseudonym not in str(teacher.id)
