"""PDF documents (REQ-CNT-012, 013, 019, 021; DEC-003, DEC-064).

Upload: checked by signature, size (20 MB) and pages (100), stored privately, text extracted
by a background job. Access: the owner, the school admin, or anyone who can read a course
whose lesson shows the document. Browsers only get 5-minute presigned URLs."""

import asyncio
import contextlib
import hashlib
import re
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.db import get_session_factory
from app.core.errors import AppError, forbidden, not_found
from app.core.ids import uuid7
from app.core.rate_limit import hit
from app.core.rls import set_rls_context
from app.domain.plain_text import plain_text
from app.integrations import pdf
from app.integrations.storage import PRESIGN_SECONDS, StorageError, get_storage
from app.modules.content import access
from app.modules.content.models import (
    BlockKind,
    ContentScope,
    Course,
    Document,
    ExtractionStatus,
    Lesson,
    LessonBlock,
)
from app.modules.identity.models import UserRole
from app.modules.school import scope as school_scope

UPLOADS_PER_HOUR = 30
PARSE_TIMEOUT_SECONDS = 20
EXTRACT_TIMEOUT_SECONDS = 120
MIN_TEXT_CHARS = 40  # below this, the PDF is treated as scanned (no text layer)
PDF = "application/pdf"

_UNSAFE_NAME = re.compile(r"[\\/:*?\"<>|\x00-\x1f]+")


def safe_filename(name: str | None) -> str:
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = _UNSAFE_NAME.sub(" ", plain_text(base)).strip(" .")[:180]
    if not base:
        base = "document"
    return base if base.lower().endswith(".pdf") else f"{base}.pdf"


def out(doc: Document, principal: Principal) -> dict[str, Any]:
    return {
        "id": doc.id,
        "scope": ContentScope.GLOBAL if doc.school_id is None else ContentScope.SCHOOL,
        "original_filename": doc.original_filename,
        "size_bytes": doc.size_bytes,
        "page_count": doc.page_count,
        "extraction_status": doc.extraction_status,
        "error_code": doc.error_code,
        "owner_id": doc.owner_id,
        "created_at": doc.created_at,
        "can_delete": _can_manage(principal, doc),
    }


def _can_manage(principal: Principal, doc: Document) -> bool:
    if doc.school_id is None:
        return principal.role == UserRole.SUPER_ADMIN
    if principal.school_id != doc.school_id:
        return False
    return principal.role == UserRole.SCHOOL_ADMIN or doc.owner_id == principal.user_id


async def _shown_in_readable_course(
    session: AsyncSession, principal: Principal, doc: Document
) -> bool:
    course_ids = (
        await session.execute(
            select(Lesson.course_id)
            .join(LessonBlock, LessonBlock.lesson_id == Lesson.id)
            .where(
                LessonBlock.kind == BlockKind.DOCUMENT,
                LessonBlock.body["document_id"].astext == str(doc.id),
            )
            .distinct()
            .limit(50)
        )
    ).scalars()
    for course_id in list(course_ids):
        course = await session.get(Course, course_id)
        if course is not None and await access.can_read(session, principal, course):
            return True
    return False


async def readable_document(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> Document:
    doc = await session.get(Document, document_id)
    if doc is None:
        raise not_found()
    if _can_manage(principal, doc) or await _shown_in_readable_course(session, principal, doc):
        return doc
    raise not_found()


async def upload(
    session: AsyncSession, principal: Principal, data: bytes, filename: str | None
) -> Document:
    await hit(
        "content_document_upload",
        str(principal.user_id),
        limit=UPLOADS_PER_HOUR,
        window_seconds=3600,
    )
    if len(data) > pdf.MAX_BYTES:
        raise AppError(413, "file_too_large", "Le fichier dépasse 20 Mo.")
    try:
        pages = await asyncio.wait_for(
            asyncio.to_thread(pdf.inspect_pdf, data), timeout=PARSE_TIMEOUT_SECONDS
        )
    except pdf.PdfRejectedError as exc:
        status = 415 if exc.code == "not_a_pdf" else 422
        raise AppError(status, exc.code, exc.detail) from None
    except TimeoutError:
        raise AppError(422, "invalid_pdf", "Ce PDF est trop complexe à analyser.") from None
    school_id = (
        None if principal.role == UserRole.SUPER_ADMIN else school_scope.school_id_of(principal)
    )
    doc_id = uuid7()
    doc = Document(
        id=doc_id,
        school_id=school_id,
        owner_id=principal.user_id,
        original_filename=safe_filename(filename),
        storage_key=f"documents/{school_id or 'global'}/{doc_id}.pdf",
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        page_count=pages,
        extraction_status=ExtractionStatus.PENDING,
        created_at=utcnow(),
    )
    try:
        await get_storage().put(doc.storage_key, data, PDF)
    except StorageError:
        raise AppError(
            503, "storage_unavailable", "Le stockage des fichiers est indisponible."
        ) from None
    session.add(doc)
    await session.flush()
    await audit(
        session,
        "content.document_uploaded",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=school_id,
        target_type="document",
        target_id=doc.id,
        metadata={"pages": pages, "size_bytes": len(data)},
    )
    return doc


async def list_documents(session: AsyncSession, principal: Principal) -> list[Document]:
    """The documents an author can put in a lesson: SA → library; admin → the school's;
    teacher → their own."""
    stmt = select(Document).order_by(Document.created_at.desc()).limit(200)
    if principal.role == UserRole.SUPER_ADMIN:
        stmt = stmt.where(Document.school_id.is_(None))
    elif principal.role == UserRole.SCHOOL_ADMIN:
        stmt = stmt.where(Document.school_id == school_scope.school_id_of(principal))
    else:
        stmt = stmt.where(
            Document.school_id == school_scope.school_id_of(principal),
            Document.owner_id == principal.user_id,
        )
    return list((await session.execute(stmt)).scalars())


def download_url(doc: Document) -> dict[str, Any]:
    return {
        "url": get_storage().presigned_get(
            doc.storage_key, filename=doc.original_filename, content_type=PDF
        ),
        "expires_at": utcnow() + timedelta(seconds=PRESIGN_SECONDS),
    }


def text_of(doc: Document) -> str:
    match doc.extraction_status:
        case ExtractionStatus.DONE:
            return doc.extracted_text or ""
        case ExtractionStatus.NO_TEXT:
            raise AppError(
                409,
                "no_text",
                "Ce PDF ne contient pas de texte (document scanné) : la génération IA n'est pas "
                "possible.",
            )
        case ExtractionStatus.FAILED:
            raise AppError(409, "extraction_failed", "Le texte de ce PDF n'a pas pu être lu.")
        case _:
            raise AppError(409, "extraction_pending", "Le texte est en cours d'extraction.")


async def delete_document(
    session: AsyncSession, principal: Principal, document_id: uuid.UUID
) -> str:
    """Returns the storage key, removed by the caller once the deletion is committed."""
    doc = await readable_document(session, principal, document_id)
    if not _can_manage(principal, doc):
        raise forbidden()
    in_use = await session.scalar(
        select(
            exists().where(
                LessonBlock.kind == BlockKind.DOCUMENT,
                LessonBlock.body["document_id"].astext == str(doc.id),
            )
        )
    )
    if in_use:
        raise AppError(409, "document_in_use", "Ce document est utilisé dans une leçon.")
    key = doc.storage_key
    await session.delete(doc)
    await audit(
        session,
        "content.document_deleted",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=doc.school_id,
        target_type="document",
        target_id=doc.id,
    )
    return key


async def usable_in_course(
    session: AsyncSession, principal: Principal, course: Course, document_id: uuid.UUID
) -> Document:
    """A `document` block shows a document of the course's own school (or of the library, for
    a library course) that its author can read."""
    doc = await readable_document(session, principal, document_id)
    if doc.school_id != course.school_id:
        raise AppError(
            422, "document_unavailable", "Ce document n'appartient pas à l'espace de ce cours."
        )
    return doc


async def remove_object(key: str) -> None:
    # An orphan object is harmless: nothing can reach it without its row.
    with contextlib.suppress(StorageError):
        await get_storage().delete(key)


# --- background extraction ----------------------------------------------------------------


async def extract_document_text(_ctx: dict[str, Any], document_id: str) -> str:
    """arq job: read the PDF's text layer for AI generation (REQ-CNT-013)."""
    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_context(session, role="system")
        doc = (
            await session.execute(
                select(Document).where(Document.id == uuid.UUID(document_id)).with_for_update()
            )
        ).scalar_one_or_none()
        if doc is None or doc.extraction_status not in (
            ExtractionStatus.PENDING,
            ExtractionStatus.PROCESSING,
        ):
            return "skipped"
        try:
            data = await get_storage().get(doc.storage_key)
            text = await asyncio.wait_for(
                asyncio.to_thread(pdf.extract_text, data), timeout=EXTRACT_TIMEOUT_SECONDS
            )
        except (StorageError, pdf.PdfRejectedError, TimeoutError) as exc:
            doc.extraction_status = ExtractionStatus.FAILED
            doc.error_code = getattr(exc, "code", None) or type(exc).__name__[:40]
            doc.extracted_at = utcnow()
            return "failed"
        if len(text.strip()) < MIN_TEXT_CHARS:
            doc.extraction_status = ExtractionStatus.NO_TEXT
            doc.extracted_text = None
        else:
            doc.extraction_status = ExtractionStatus.DONE
            doc.extracted_text = text
        doc.error_code = None
        doc.extracted_at = utcnow()
        return doc.extraction_status.value
