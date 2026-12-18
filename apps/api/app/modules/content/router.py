"""Content API (`/api/v1/content`, API_SPEC §3.10) and the super-admin library grants
(`/api/v1/platform/schools/{id}/library`, API_SPEC §3.4)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile, status

from app.core.authz import DbSession, Principal, Staff, Student, SuperAdmin, require_roles
from app.core.jobs import enqueue
from app.core.pagination import Cursor, Limit, Page
from app.integrations.pdf import MAX_BYTES as MAX_PDF_BYTES
from app.modules.content import access, courses, documents, generation, learner, lessons, notions
from app.modules.content.models import ContentScope, PublicationStatus
from app.modules.content.schemas import (
    AIJobIn,
    AIJobOut,
    AssignmentIn,
    AssignmentOut,
    BlockIn,
    BlockOut,
    BlockPatch,
    BulkPublishIn,
    CourseCreate,
    CourseDetail,
    CoursePatch,
    CourseSummary,
    DocumentOut,
    DocumentTextOut,
    DownloadUrlOut,
    ExerciseIn,
    ExerciseOut,
    ExercisePatch,
    LessonCreate,
    LessonDetail,
    LessonPatch,
    LibraryCourse,
    LibraryIn,
    NotionCreate,
    NotionIdsIn,
    NotionOut,
    OrderIn,
)
from app.modules.identity.models import UserRole

content_router = APIRouter(prefix="/content", tags=["content"])
library_router = APIRouter(prefix="/platform", tags=["platform"])
learn_router = APIRouter(prefix="/learning", tags=["learning"])

# Authors: super-admin (global library), school admins and teachers (their school).
Author = Annotated[
    Principal,
    Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.SCHOOL_ADMIN, UserRole.TEACHER)),
]


def _no_content() -> Response:
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- courses ------------------------------------------------------------------------------


@content_router.get("/courses", response_model=Page[CourseSummary])
async def list_courses(
    principal: Author,
    session: DbSession,
    limit: Limit = 50,
    cursor: Cursor = None,
    scope: ContentScope | None = None,
    language: Annotated[str | None, Query(max_length=8)] = None,
    level: Annotated[str | None, Query(pattern=r"^(A1|A2|B1|B2|C1|C2)$")] = None,
    status_: Annotated[PublicationStatus | None, Query(alias="status")] = None,
    mine: bool = False,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[CourseSummary]:
    return await courses.list_courses(
        session,
        principal,
        limit=limit,
        cursor=cursor,
        scope=scope,
        language=language,
        level=level,
        status=status_,
        mine=mine,
        q=q,
    )


@content_router.post("/courses", response_model=CourseDetail, status_code=201)
async def create_course(body: CourseCreate, principal: Author, session: DbSession) -> CourseDetail:
    return await courses.create_course(session, principal, body)


@content_router.get("/courses/{course_id}", response_model=CourseDetail)
async def get_course(course_id: uuid.UUID, principal: Author, session: DbSession) -> CourseDetail:
    course = await access.readable_course(session, principal, course_id)
    return await courses.detail(session, principal, course)


@content_router.patch("/courses/{course_id}", response_model=CourseDetail)
async def patch_course(
    course_id: uuid.UUID, body: CoursePatch, principal: Author, session: DbSession
) -> CourseDetail:
    return await courses.patch_course(session, principal, course_id, body)


@content_router.delete("/courses/{course_id}", status_code=204)
async def archive_course(course_id: uuid.UUID, principal: Author, session: DbSession) -> Response:
    await courses.archive_course(session, principal, course_id)
    return _no_content()


@content_router.post("/courses/{course_id}/publish", response_model=CourseDetail)
async def publish_course(
    course_id: uuid.UUID, principal: Author, session: DbSession
) -> CourseDetail:
    return await courses.publish_course(session, principal, course_id)


@content_router.post(
    "/courses/{course_id}/copy-to-school", response_model=CourseDetail, status_code=201
)
async def copy_to_school(
    course_id: uuid.UUID, principal: Staff, session: DbSession
) -> CourseDetail:
    return await courses.copy_to_school(session, principal, course_id)


@content_router.get("/courses/{course_id}/assignments", response_model=list[AssignmentOut])
async def list_assignments(
    course_id: uuid.UUID, principal: Staff, session: DbSession
) -> list[AssignmentOut]:
    return await courses.list_assignments(session, principal, course_id)


@content_router.post(
    "/courses/{course_id}/assignments", response_model=AssignmentOut, status_code=201
)
async def assign(
    course_id: uuid.UUID, body: AssignmentIn, principal: Staff, session: DbSession
) -> AssignmentOut:
    return await courses.assign(session, principal, course_id, body)


@content_router.delete("/assignments/{assignment_id}", status_code=204)
async def unassign(assignment_id: uuid.UUID, principal: Staff, session: DbSession) -> Response:
    await courses.unassign(session, principal, assignment_id)
    return _no_content()


# --- lessons and blocks -------------------------------------------------------------------


@content_router.post("/courses/{course_id}/lessons", response_model=LessonDetail, status_code=201)
async def create_lesson(
    course_id: uuid.UUID, body: LessonCreate, principal: Author, session: DbSession
) -> LessonDetail:
    return await lessons.create_lesson(session, principal, course_id, body)


@content_router.put("/courses/{course_id}/lessons/order", status_code=204)
async def reorder_lessons(
    course_id: uuid.UUID, body: OrderIn, principal: Author, session: DbSession
) -> Response:
    await lessons.reorder_lessons(session, principal, course_id, body)
    return _no_content()


@content_router.get("/lessons/{lesson_id}", response_model=LessonDetail)
async def get_lesson(lesson_id: uuid.UUID, principal: Author, session: DbSession) -> LessonDetail:
    return await lessons.get_lesson(session, principal, lesson_id)


@content_router.patch("/lessons/{lesson_id}", response_model=LessonDetail)
async def patch_lesson(
    lesson_id: uuid.UUID, body: LessonPatch, principal: Author, session: DbSession
) -> LessonDetail:
    return await lessons.patch_lesson(session, principal, lesson_id, body)


@content_router.delete("/lessons/{lesson_id}", status_code=204)
async def delete_lesson(lesson_id: uuid.UUID, principal: Author, session: DbSession) -> Response:
    await lessons.delete_lesson(session, principal, lesson_id)
    return _no_content()


@content_router.post("/lessons/{lesson_id}/blocks", response_model=BlockOut, status_code=201)
async def create_block(
    lesson_id: uuid.UUID, body: BlockIn, principal: Author, session: DbSession
) -> BlockOut:
    return await lessons.create_block(session, principal, lesson_id, body)


@content_router.put("/lessons/{lesson_id}/blocks/order", status_code=204)
async def reorder_blocks(
    lesson_id: uuid.UUID, body: OrderIn, principal: Author, session: DbSession
) -> Response:
    await lessons.reorder_blocks(session, principal, lesson_id, body)
    return _no_content()


@content_router.patch("/blocks/{block_id}", response_model=BlockOut)
async def patch_block(
    block_id: uuid.UUID, body: BlockPatch, principal: Author, session: DbSession
) -> BlockOut:
    return await lessons.patch_block(session, principal, block_id, body)


@content_router.delete("/blocks/{block_id}", status_code=204)
async def delete_block(block_id: uuid.UUID, principal: Author, session: DbSession) -> Response:
    await lessons.delete_block(session, principal, block_id)
    return _no_content()


# --- exercises ----------------------------------------------------------------------------


@content_router.post("/lessons/{lesson_id}/exercises", response_model=ExerciseOut, status_code=201)
async def create_exercise(
    lesson_id: uuid.UUID, body: ExerciseIn, principal: Author, session: DbSession
) -> ExerciseOut:
    return await lessons.create_exercise(session, principal, lesson_id, body)


@content_router.post("/lessons/{lesson_id}/exercises/publish", response_model=list[ExerciseOut])
async def publish_exercises(
    lesson_id: uuid.UUID, body: BulkPublishIn, principal: Author, session: DbSession
) -> list[ExerciseOut]:
    return await lessons.publish_exercises(session, principal, lesson_id, body)


@content_router.patch("/exercises/{exercise_id}", response_model=ExerciseOut)
async def patch_exercise(
    exercise_id: uuid.UUID, body: ExercisePatch, principal: Author, session: DbSession
) -> ExerciseOut:
    return await lessons.patch_exercise(session, principal, exercise_id, body)


@content_router.delete("/exercises/{exercise_id}", status_code=204)
async def delete_exercise(
    exercise_id: uuid.UUID, principal: Author, session: DbSession
) -> Response:
    await lessons.delete_exercise(session, principal, exercise_id)
    return _no_content()


@content_router.post("/exercises/{exercise_id}/publish", response_model=ExerciseOut)
async def publish_exercise(
    exercise_id: uuid.UUID, principal: Author, session: DbSession
) -> ExerciseOut:
    return await lessons.publish_exercise(session, principal, exercise_id)


@content_router.put("/exercises/{exercise_id}/notions", response_model=ExerciseOut)
async def set_exercise_notions(
    exercise_id: uuid.UUID, body: NotionIdsIn, principal: Author, session: DbSession
) -> ExerciseOut:
    return await lessons.set_exercise_notions(session, principal, exercise_id, body.notion_ids)


# --- notions ------------------------------------------------------------------------------


@content_router.get("/notions", response_model=Page[NotionOut])
async def list_notions(
    principal: Author,
    session: DbSession,
    language: Annotated[str | None, Query(max_length=8)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Page[NotionOut]:
    return await notions.list_notions(
        session, principal, language=language, q=q, limit=limit, cursor=cursor
    )


@content_router.post(
    "/notions",
    response_model=NotionOut,
    status_code=201,
    responses={200: {"model": NotionOut, "description": "Existing notion with the same key"}},
)
async def create_notion(
    body: NotionCreate, principal: Author, session: DbSession, response: Response
) -> NotionOut:
    notion, created = await notions.create_notion(session, principal, body)
    if not created:
        response.status_code = status.HTTP_200_OK
    return notion


# --- documents ----------------------------------------------------------------------------


@content_router.post("/documents", response_model=DocumentOut, status_code=202)
async def upload_document(
    principal: Author, session: DbSession, file: Annotated[UploadFile, File()]
) -> DocumentOut:
    data = await file.read(MAX_PDF_BYTES + 1)
    doc = await documents.upload(session, principal, data, file.filename)
    out = DocumentOut.model_validate(documents.out(doc, principal))
    # The worker reads the row in its own transaction: commit before enqueueing.
    await session.commit()
    await enqueue("extract_document_text", str(doc.id))
    return out


@content_router.get("/documents", response_model=list[DocumentOut])
async def list_documents(principal: Author, session: DbSession) -> list[DocumentOut]:
    return [
        DocumentOut.model_validate(documents.out(doc, principal))
        for doc in await documents.list_documents(session, principal)
    ]


@content_router.get("/documents/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: uuid.UUID, principal: Author, session: DbSession
) -> DocumentOut:
    doc = await documents.readable_document(session, principal, document_id)
    return DocumentOut.model_validate(documents.out(doc, principal))


@content_router.get("/documents/{document_id}/download-url", response_model=DownloadUrlOut)
async def document_download_url(
    document_id: uuid.UUID, principal: Author, session: DbSession
) -> DownloadUrlOut:
    doc = await documents.readable_document(session, principal, document_id)
    return DownloadUrlOut.model_validate(documents.download_url(doc))


@content_router.get("/documents/{document_id}/text", response_model=DocumentTextOut)
async def document_text(
    document_id: uuid.UUID, principal: Author, session: DbSession
) -> DocumentTextOut:
    doc = await documents.readable_document(session, principal, document_id)
    return DocumentTextOut(extracted_text=documents.text_of(doc))


@content_router.delete("/documents/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID, principal: Author, session: DbSession
) -> Response:
    key = await documents.delete_document(session, principal, document_id)
    await session.commit()
    await documents.remove_object(key)
    return _no_content()


# --- AI drafts ----------------------------------------------------------------------------


@content_router.post(
    "/lessons/{lesson_id}/ai-jobs",
    response_model=AIJobOut,
    status_code=202,
)
async def request_ai_drafts(
    lesson_id: uuid.UUID,
    body: AIJobIn,
    principal: Author,
    session: DbSession,
    idempotency_key: Annotated[
        str | None, Header(alias="Idempotency-Key", max_length=100, pattern=r"^[\w.:-]+$")
    ] = None,
) -> AIJobOut:
    job, created = await generation.create_job(session, principal, lesson_id, body, idempotency_key)
    out = generation.job_out(job)
    if created:
        # The worker reads the job in its own transaction: commit before enqueueing.
        await session.commit()
        await enqueue("run_ai_generation", str(job.id))
    return out


@content_router.get("/ai-jobs", response_model=list[AIJobOut])
async def list_ai_jobs(
    lesson_id: uuid.UUID, principal: Author, session: DbSession
) -> list[AIJobOut]:
    return await generation.list_jobs(session, principal, lesson_id)


@content_router.get("/ai-jobs/{job_id}", response_model=AIJobOut)
async def get_ai_job(job_id: uuid.UUID, principal: Author, session: DbSession) -> AIJobOut:
    return generation.job_out(await generation.readable_job(session, principal, job_id))


# --- library grants -----------------------------------------------------------------------


@library_router.get("/schools/{school_id}/library", response_model=list[LibraryCourse])
async def get_library(
    school_id: uuid.UUID, principal: SuperAdmin, session: DbSession
) -> list[LibraryCourse]:
    return await courses.library_of(session, school_id)


@library_router.put("/schools/{school_id}/library", response_model=list[LibraryCourse])
async def set_library(
    school_id: uuid.UUID, body: LibraryIn, principal: SuperAdmin, session: DbSession
) -> list[LibraryCourse]:
    return await courses.set_library(session, principal, school_id, body)


# --- learner (read only) ------------------------------------------------------------------


@learn_router.get("/courses", response_model=list[learner.LearnerCourse])
async def learner_courses(
    principal: Student,
    session: DbSession,
    language: Annotated[str | None, Query(max_length=8)] = None,
) -> list[learner.LearnerCourse]:
    return await learner.list_courses(session, principal, language=language)


@learn_router.get("/courses/{course_id}", response_model=learner.LearnerCourseDetail)
async def learner_course(
    course_id: uuid.UUID, principal: Student, session: DbSession
) -> learner.LearnerCourseDetail:
    return await learner.get_course(session, principal, course_id)


@learn_router.get("/lessons/{lesson_id}", response_model=learner.LearnerLesson)
async def learner_lesson(
    lesson_id: uuid.UUID, principal: Student, session: DbSession
) -> learner.LearnerLesson:
    return await learner.get_lesson(session, principal, lesson_id)


@learn_router.get(
    "/documents/{document_id}/download-url", response_model=learner.LearnerDownloadUrl
)
async def learner_document_url(
    document_id: uuid.UUID, principal: Student, session: DbSession
) -> learner.LearnerDownloadUrl:
    return await learner.document_url(session, principal, document_id)
