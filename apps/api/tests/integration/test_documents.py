"""PDF documents (REQ-CNT-012, 013, 019, 021; DEC-064)."""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations import pdf
from app.integrations.storage import MemoryStorage, get_storage
from app.modules.content.documents import extract_document_text
from app.modules.identity.models import UserRole
from tests.factories import make_user
from tests.helpers import login, login_as
from tests.integration.test_content import API, _course, _school, _teacher
from tests.pdfs import make_pdf

TEXT = "The simple present describes habits. I walk to school every day. She reads books."


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    jobs: list[tuple[str, str]] = []

    async def fake_enqueue(function: str, *args: str) -> None:
        jobs.append((function, *args))  # type: ignore[arg-type]

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)
    return jobs


def _storage() -> MemoryStorage:
    storage = get_storage()
    assert isinstance(storage, MemoryStorage)
    return storage


async def _upload(
    client: AsyncClient, data: bytes, name: str = "cours.pdf", content_type: str = "application/pdf"
) -> Any:
    return await client.post(f"{API}/documents", files={"file": (name, data, content_type)})


async def _lesson(client: AsyncClient, **course: Any) -> dict[str, Any]:
    created = await _course(client, **course)
    resp = await client.post(
        f"{API}/courses/{created['id']}/lessons", json={"title": "L1", "objective": "O"}
    )
    return {"course": created, **resp.json()}


async def test_upload_then_extraction(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, str]]
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)

    resp = await _upload(client, make_pdf([TEXT, "Second page."]), name="../../etc/Unité 1.pdf")
    assert resp.status_code == 202, resp.text
    doc = resp.json()
    assert doc["extraction_status"] == "pending" and doc["page_count"] == 2
    assert doc["original_filename"] == "Unité 1.pdf" and doc["can_delete"] is True
    assert queued == [("extract_document_text", doc["id"])]

    pending = await client.get(f"{API}/documents/{doc['id']}/text")
    assert pending.status_code == 409 and pending.json()["code"] == "extraction_pending"

    assert await extract_document_text({}, doc["id"]) == "done"
    assert (await client.get(f"{API}/documents/{doc['id']}")).json()["extraction_status"] == "done"
    text = (await client.get(f"{API}/documents/{doc['id']}/text")).json()["extracted_text"]
    assert "I walk to school every day." in text and "Second page." in text

    url = (await client.get(f"{API}/documents/{doc['id']}/download-url")).json()
    assert "expires=300" in url["url"] and url["expires_at"]
    assert [d["id"] for d in (await client.get(f"{API}/documents")).json()] == [doc["id"]]


async def test_a_scanned_pdf_is_flagged_without_text(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, str]]
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    doc = (await _upload(client, make_pdf(["", ""]))).json()
    assert await extract_document_text({}, doc["id"]) == "no_text"
    resp = await client.get(f"{API}/documents/{doc['id']}/text")
    assert resp.status_code == 409 and resp.json()["code"] == "no_text"
    assert "scanné" in resp.json()["detail"]


@pytest.mark.parametrize(
    ("data", "name", "status", "code"),
    [
        (b"MZ\x90\x00\x03 fake executable", "cours.pdf", 415, "not_a_pdf"),
        (b"<html><script>alert(1)</script>", "cours.pdf", 415, "not_a_pdf"),
        (b"%PDF-1.7 broken", "cours.pdf", 422, "invalid_pdf"),
        (make_pdf([""] * (pdf.MAX_PAGES + 1)), "long.pdf", 422, "too_many_pages"),
        (b"%PDF-" + b"0" * pdf.MAX_BYTES, "big.pdf", 413, "file_too_large"),
    ],
)
async def test_uploads_are_checked_by_content(
    client: AsyncClient,
    owner_db: AsyncSession,
    queued: list[tuple[str, str]],
    data: bytes,
    name: str,
    status: int,
    code: str,
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    resp = await _upload(client, data, name=name)
    assert resp.status_code == status and resp.json()["code"] == code
    assert queued == [] and _storage().objects == {}


async def test_a_pdf_named_otherwise_is_still_a_pdf(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, str]]
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    await login(client, teacher.email)
    resp = await _upload(client, make_pdf([TEXT]), name="notes.txt", content_type="text/plain")
    assert resp.status_code == 202 and resp.json()["original_filename"] == "notes.txt.pdf"


async def test_documents_in_lessons_and_deletion(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, str]]
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await _teacher(owner_db, school)
    colleague = await _teacher(owner_db, school)
    await login(client, teacher.email)
    doc = (await _upload(client, make_pdf([TEXT]))).json()
    lesson = await _lesson(client)
    block = await client.post(
        f"{API}/lessons/{lesson['id']}/blocks",
        json={"kind": "document", "body": {"document_id": doc["id"]}},
    )
    assert block.status_code == 201, block.text

    in_use = await client.delete(f"{API}/documents/{doc['id']}")
    assert in_use.status_code == 409 and in_use.json()["code"] == "document_in_use"

    await login(client, colleague.email)  # a colleague's private document stays private
    assert (await client.get(f"{API}/documents/{doc['id']}")).status_code == 404
    own = await _lesson(client)
    borrowed = await client.post(
        f"{API}/lessons/{own['id']}/blocks",
        json={"kind": "document", "body": {"document_id": doc["id"]}},
    )
    assert borrowed.status_code == 404

    await login(client, teacher.email)
    assert (await client.delete(f"{API}/blocks/{block.json()['id']}")).status_code == 204
    key = next(iter(_storage().objects))
    assert (await client.delete(f"{API}/documents/{doc['id']}")).status_code == 204
    assert key not in _storage().objects
    assert (await client.get(f"{API}/documents/{doc['id']}")).status_code == 404


async def test_another_schools_document_is_unreachable(
    client: AsyncClient, owner_db: AsyncSession, queued: list[tuple[str, str]]
) -> None:
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    teacher_a = await _teacher(owner_db, school_a)
    admin_b = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_b)
    await login(client, teacher_a.email)
    doc = (await _upload(client, make_pdf([TEXT]))).json()

    await login(client, admin_b.email)
    for method, suffix in (
        ("GET", ""),
        ("GET", "/download-url"),
        ("GET", "/text"),
        ("DELETE", ""),
    ):
        resp = await client.request(method, f"{API}/documents/{doc['id']}{suffix}")
        assert resp.status_code == 404, (method, suffix)
    lesson = await _lesson(client)
    resp = await client.post(
        f"{API}/lessons/{lesson['id']}/blocks",
        json={"kind": "document", "body": {"document_id": doc["id"]}},
    )
    assert resp.status_code == 404
    assert (await client.get(f"{API}/documents")).json() == []


async def test_library_documents_follow_the_course_grants(
    client: AsyncClient,
    other_client: AsyncClient,
    owner_db: AsyncSession,
    queued: list[tuple[str, str]],
) -> None:
    school_a = await _school(owner_db, "École A")
    school_b = await _school(owner_db, "École B")
    admin_a = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_a)
    admin_b = await make_user(owner_db, UserRole.SCHOOL_ADMIN, school=school_b)
    teacher_a = await _teacher(owner_db, school_a)

    await login_as(other_client, owner_db, UserRole.SUPER_ADMIN)
    doc = (await _upload(other_client, make_pdf([TEXT]))).json()
    assert doc["scope"] == "global"
    lesson = await _lesson(other_client)
    block = await other_client.post(
        f"{API}/lessons/{lesson['id']}/blocks",
        json={"kind": "document", "body": {"document_id": doc["id"]}},
    )
    assert block.status_code == 201
    # Make the course publishable, publish it and grant school A.
    notion = (
        await other_client.post(
            f"{API}/notions",
            json={"language_code": "en", "kind": "vocabulary", "front": "walk", "back": "marcher"},
        )
    ).json()
    exercise = await other_client.post(
        f"{API}/lessons/{lesson['id']}/exercises",
        json={
            "usage": "assessment",
            "type": "short_answer",
            "skill": "vocabulary",
            "prompt": {"question": "Translate: marcher"},
            "answer_key": {"accepted": ["walk"]},
            "notion_ids": [notion["id"]],
        },
    )
    await other_client.post(f"{API}/exercises/{exercise.json()['id']}/publish")
    course_id = lesson["course"]["id"]
    assert (await other_client.post(f"{API}/courses/{course_id}/publish")).status_code == 200

    await login(client, admin_a.email)
    assert (await client.get(f"{API}/documents/{doc['id']}")).status_code == 404  # not granted
    await other_client.put(
        f"/api/v1/platform/schools/{school_a.id}/library", json={"course_ids": [course_id]}
    )
    seen = await client.get(f"{API}/documents/{doc['id']}")
    assert seen.status_code == 200 and seen.json()["can_delete"] is False
    assert (await client.get(f"{API}/documents/{doc['id']}/download-url")).status_code == 200
    assert (await client.delete(f"{API}/documents/{doc['id']}")).status_code == 403

    await login(client, teacher_a.email)  # the copy keeps showing the library document
    copy = (await client.post(f"{API}/courses/{course_id}/copy-to-school")).json()
    await other_client.put(
        f"/api/v1/platform/schools/{school_a.id}/library", json={"course_ids": []}
    )
    copied_lesson = copy["lessons"][0]["id"]
    blocks = (await client.get(f"{API}/lessons/{copied_lesson}")).json()["blocks"]
    assert blocks[0]["body"] == {"document_id": doc["id"]}
    assert (await client.get(f"{API}/documents/{doc['id']}")).status_code == 200

    await login(client, admin_b.email)
    assert (await client.get(f"{API}/documents/{doc['id']}")).status_code == 404
