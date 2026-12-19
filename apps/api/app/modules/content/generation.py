"""AI drafts from a lesson or a PDF (REQ-CNT-014, DEC-026; AI_ARCHITECTURE §7.4, §8, §12).

The request is queued; a worker calls the AI gateway, then THIS code decides what is kept:
each exercise is revalidated by the schema of its type and must be anchored in the source
text. Everything created is a `draft` (origin `ai_generated`) that the author reviews and
publishes; the AI never writes to the database itself."""

import difflib
import hashlib
import hmac
import json
import re
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.db import get_session_factory
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.rate_limit import hit
from app.core.rls import set_rls_context
from app.domain.exercises import ExerciseSpecError, validate_exercise
from app.integrations.llm import gateway
from app.integrations.llm.types import AIFeature, LLMMessage
from app.modules.content import access, documents, notions
from app.modules.content.models import (
    AIGenerationJob,
    AIJobKind,
    AIJobStatus,
    BlockKind,
    ContentScope,
    Course,
    Document,
    Exercise,
    ExerciseNotion,
    ExerciseOrigin,
    ExerciseType,
    ExerciseUsage,
    Lesson,
    LessonBlock,
    NotionKind,
    ReviewStatus,
    Skill,
)
from app.modules.content.schemas import AIJobIn, AIJobOut
from app.modules.identity.models import UserRole
from app.modules.platform.models import AIUsage, AIUsageFeature, AIUsageStatus
from app.modules.platform.settings_store import load_raw_settings
from app.prompts.content_generation.v2.schema import GenerationOutput

PROMPT_VERSION = "v2"
PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts" / "content_generation" / PROMPT_VERSION
MAX_SOURCE_CHARS = 30_000  # AI_ARCHITECTURE §12.1
MIN_SOURCE_CHARS = 80
ANCHOR_RATIO = 0.8
JOBS_PER_USER_PER_HOUR = 20
DEFAULT_JOBS_PER_SCHOOL_PER_DAY = 50

_DELIMITERS = re.compile(r"</?\s*(lesson_source|task)\b[^>]*>", re.IGNORECASE)
_SPACES = re.compile(r"\s+")


def job_out(job: AIGenerationJob) -> AIJobOut:
    return AIJobOut(
        id=job.id,
        lesson_id=job.lesson_id,
        kind=job.kind,
        status=job.status,
        source_document_id=job.source_document_id,
        params=job.params,
        result_summary=job.result_summary,
        error_code=job.error_code,
        prompt_version=job.prompt_version,
        created_at=job.created_at,
        finished_at=job.finished_at,
    )


# --- source text --------------------------------------------------------------------------


async def lesson_text(session: AsyncSession, lesson: Lesson) -> str:
    """The lesson's own content as plain text: objective, text, examples, vocabulary, audio."""
    parts = [lesson.title, lesson.objective]
    blocks = (
        await session.execute(
            select(LessonBlock)
            .where(LessonBlock.lesson_id == lesson.id)
            .order_by(LessonBlock.position)
        )
    ).scalars()
    for block in blocks:
        body = block.body
        match block.kind:
            case BlockKind.TEXT | BlockKind.AUDIO_TTS:
                parts.append(str(body.get("text", "")))
            case BlockKind.EXAMPLE:
                parts.append(str(body.get("text", "")))
                if body.get("translation"):
                    parts.append(f"({body['translation']})")
            case BlockKind.VOCABULARY_LIST:
                for item in body.get("items", []):
                    line = f"{item.get('term')} — {item.get('translation')}"
                    if item.get("example"):
                        line += f". {item['example']}"
                    parts.append(line)
            case _:
                pass
    return "\n\n".join(p for p in parts if p).strip()


def neutralize(text: str) -> str:
    """Source text is data: it may not close or open our delimiters (prompt injection)."""
    return _DELIMITERS.sub(lambda m: m.group(0).replace("<", "\u2039").replace(">", "\u203a"), text)


def build_messages(task: dict[str, Any], source: str) -> list[LLMMessage]:
    system = (PROMPT_DIR / "system.md").read_text(encoding="utf-8")
    user = (
        f"<task>{json.dumps(task, ensure_ascii=False)}</task>\n"
        f"<lesson_source>\n{neutralize(source[:MAX_SOURCE_CHARS])}\n</lesson_source>"
    )
    return [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user)]


_MARKUP = re.compile(r"[*_`]+")
_ELLIPSIS = re.compile(r"\.\.\.|\u2026")


def _normalize(text: str) -> str:
    # Formatting marks (**bold**, _italic_, `code`) are not part of the quoted words.
    text = _MARKUP.sub("", text.replace("\u2019", "'").replace("\u2018", "'"))
    return _SPACES.sub(" ", text).strip().casefold()


def anchored(excerpt: str, source: str) -> bool:
    """The excerpt must come from the source (≥ 80 % of it found as one passage). An excerpt
    that joins passages with an ellipsis is anchored when every passage is."""
    parts = [p for p in (_normalize(x) for x in _ELLIPSIS.split(excerpt)) if len(p) >= 3]
    if len(parts) > 1:
        return all(_anchored_part(part, _normalize(source)) for part in parts)
    return _anchored_part(_normalize(excerpt), _normalize(source))


def _anchored_part(needle: str, haystack: str) -> bool:
    needle = needle.strip(" .,;:")
    if not needle:
        return False
    if needle in haystack:
        return True
    # Some PDFs are extracted without spaces between words (KI-020): compare without spaces.
    needle, haystack = needle.replace(" ", ""), haystack.replace(" ", "")
    if needle in haystack:
        return True
    matcher = difflib.SequenceMatcher(None, needle, haystack, autojunk=False)
    match = matcher.find_longest_match(0, len(needle), 0, len(haystack))
    return match.size / len(needle) >= ANCHOR_RATIO


def pseudonym(user_id: uuid.UUID) -> str:
    """Pseudonymous id sent to providers (AI_ARCHITECTURE §12.2): never the real id."""
    secret = get_settings().jwt_secret.get_secret_value().encode()
    return hmac.new(secret, user_id.bytes, hashlib.sha256).hexdigest()[:16]


# --- request ------------------------------------------------------------------------------


async def _ai_settings(session: AsyncSession) -> tuple[bool, int]:
    raw = await load_raw_settings(session)
    enabled = raw.get("ai_enabled", True) is not False
    per_day = raw.get("ai_generation_jobs_per_school_per_day", DEFAULT_JOBS_PER_SCHOOL_PER_DAY)
    return enabled, int(per_day)


async def create_job(
    session: AsyncSession,
    principal: Principal,
    lesson_id: uuid.UUID,
    body: AIJobIn,
    idempotency_key: str | None,
) -> tuple[AIGenerationJob, bool]:
    """Returns (job, created). Repeating a request with the same Idempotency-Key returns the
    job it created."""
    lesson, course = await access.editable_lesson(session, principal, lesson_id)
    if idempotency_key:
        existing = await session.scalar(
            select(AIGenerationJob).where(
                AIGenerationJob.requested_by == principal.user_id,
                AIGenerationJob.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.lesson_id != lesson.id:
                raise AppError(422, "idempotency_key_reused", "Clé d'idempotence déjà utilisée.")
            return existing, False
    enabled, per_day = await _ai_settings(session)
    if not enabled:
        raise AppError(503, "ai_disabled", "La génération par IA est désactivée par la plateforme.")
    document: Document | None = None
    if body.source == "document":
        if body.document_id is None:
            raise AppError(
                422,
                "validation_error",
                "Choisissez un document.",
                errors=[{"field": "document_id", "code": "missing", "message": "required"}],
            )
        document = await documents.usable_in_course(session, principal, course, body.document_id)
        documents.text_of(document)  # 409 no_text / extraction_pending / extraction_failed
    elif len(await lesson_text(session, lesson)) < MIN_SOURCE_CHARS:
        raise AppError(
            409,
            "source_too_short",
            "La leçon contient trop peu de texte : ajoutez du contenu ou choisissez un PDF.",
        )
    await hit(
        "ai_generation_user",
        str(principal.user_id),
        limit=JOBS_PER_USER_PER_HOUR,
        window_seconds=3600,
    )
    await hit(
        "ai_generation_school",
        str(course.school_id or "platform"),
        limit=per_day,
        window_seconds=86400,
    )
    job = AIGenerationJob(
        id=uuid7(),
        school_id=course.school_id,
        requested_by=principal.user_id,
        lesson_id=lesson.id,
        source_document_id=document.id if document else None,
        kind=body.kind,
        status=AIJobStatus.QUEUED,
        params={"source": body.source, **body.params.model_dump(mode="json")},
        result_summary={},
        prompt_version=PROMPT_VERSION,
        idempotency_key=idempotency_key,
        created_at=utcnow(),
    )
    session.add(job)
    await session.flush()
    await audit(
        session,
        "content.ai_job_requested",
        actor_id=principal.user_id,
        actor_role=principal.role.value,
        school_id=course.school_id,
        target_type="lesson",
        target_id=lesson.id,
        metadata={"job_id": str(job.id), "kind": body.kind.value, "source": body.source},
    )
    return job, True


async def readable_job(
    session: AsyncSession, principal: Principal, job_id: uuid.UUID
) -> AIGenerationJob:
    """The requester, or the admin of the job's school (SA: library jobs)."""
    job = await session.get(AIGenerationJob, job_id)
    if job is None:
        raise not_found()
    if job.requested_by == principal.user_id:
        return job
    if job.school_id is None and principal.role == UserRole.SUPER_ADMIN:
        return job
    if (
        job.school_id is not None
        and principal.role == UserRole.SCHOOL_ADMIN
        and principal.school_id == job.school_id
    ):
        return job
    raise not_found()


async def list_jobs(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> list[AIJobOut]:
    lesson, course = await access.readable_lesson(session, principal, lesson_id)
    stmt = (
        select(AIGenerationJob)
        .where(AIGenerationJob.lesson_id == lesson.id)
        .order_by(AIGenerationJob.created_at.desc())
        .limit(50)
    )
    if principal.role == UserRole.TEACHER or (
        principal.role == UserRole.SCHOOL_ADMIN and course.school_id is None
    ):
        stmt = stmt.where(AIGenerationJob.requested_by == principal.user_id)
    return [job_out(j) for j in (await session.execute(stmt)).scalars()]


# --- worker -------------------------------------------------------------------------------


async def _usage(
    session: AsyncSession, job: AIGenerationJob, calls: list[gateway.CallRecord]
) -> None:
    for call in calls:
        session.add(
            AIUsage(
                id=uuid7(),
                user_id=job.requested_by,
                school_id=job.school_id,
                feature=AIUsageFeature.GENERATION,
                provider=call.provider,
                model=call.model,
                input_tokens=call.input_tokens,
                output_tokens=call.output_tokens,
                latency_ms=call.latency_ms,
                estimated_cost_micros=0,  # pricing table arrives with real providers (Phase 10)
                status=AIUsageStatus(call.status),
                created_at=utcnow(),
            )
        )


async def _source_for(session: AsyncSession, job: AIGenerationJob, lesson: Lesson) -> str:
    if job.source_document_id is None:
        return await lesson_text(session, lesson)
    document = await session.get(Document, job.source_document_id)
    if document is None:
        raise AppError(409, "document_deleted", "Le document source a été supprimé.")
    return documents.text_of(document)


async def run_ai_generation(_ctx: dict[str, Any], job_id: str) -> str:
    """arq job (REQ-CNT-014)."""
    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_context(session, role="system")
        job = (
            await session.execute(
                select(AIGenerationJob)
                .where(AIGenerationJob.id == uuid.UUID(job_id))
                .with_for_update(skip_locked=True)
            )
        ).scalar_one_or_none()
        if job is None or job.status != AIJobStatus.QUEUED:
            return "skipped"
        job.status = AIJobStatus.RUNNING
        lesson = await session.get(Lesson, job.lesson_id)
        course = await session.get(Course, lesson.course_id) if lesson else None
        try:
            if lesson is None or course is None:
                raise AppError(404, "lesson_deleted", "La leçon a été supprimée.")
            source = await _source_for(session, job, lesson)
        except AppError as exc:
            _fail(job, exc.code)
            return "failed"
        requester = job.requested_by
        task = {
            "kind": job.kind.value,
            "count": job.params.get("count", 5),
            "types": job.params.get("types", ["mcq", "fill_blank"]),
            "language": course.language_code,
            "cefr_level": course.cefr_level,
            "lesson_title": lesson.title,
            "lesson_objective": lesson.objective,
        }
    # The provider call happens outside any transaction (up to minutes).
    try:
        result = await gateway.generate_structured(
            AIFeature.CONTENT_GENERATION,
            build_messages(task, source),
            GenerationOutput,
            metadata={
                "request_id": job_id,
                "prompt_version": PROMPT_VERSION,
                "pseudonymous_user_id": pseudonym(requester),
            },
        )
    except gateway.GatewayError as failure:
        async with factory() as session, session.begin():
            await set_rls_context(session, role="system")
            job = await session.get(AIGenerationJob, uuid.UUID(job_id))
            if job is not None:
                await _usage(session, job, failure.calls)
                _fail(job, failure.error.code)
        return "failed"
    async with factory() as session, session.begin():
        await set_rls_context(session, role="system")
        job = await session.get(AIGenerationJob, uuid.UUID(job_id))
        lesson = await session.get(Lesson, job.lesson_id) if job else None
        course = await session.get(Course, lesson.course_id) if lesson else None
        if job is None or lesson is None or course is None:
            return "skipped"
        await _usage(session, job, result.calls)
        summary = await _store(session, job, lesson, course, result.output, source)
        job.status = AIJobStatus.SUCCEEDED
        job.provider, job.model = result.provider, result.model
        job.result_summary = summary
        job.finished_at = utcnow()
        return "succeeded"


def _fail(job: AIGenerationJob, code: str) -> None:
    job.status = AIJobStatus.FAILED
    job.error_code = code[:40]
    job.finished_at = utcnow()


async def _store(
    session: AsyncSession,
    job: AIGenerationJob,
    lesson: Lesson,
    course: Course,
    output: GenerationOutput,
    source: str,
) -> dict[str, Any]:
    """Keep what passes the backend's checks; report the rest (AI_ARCHITECTURE §8)."""
    params = job.params
    count = int(params.get("count", 5))
    rejected: list[dict[str, Any]] = []
    school_id = course.school_id if course.scope != ContentScope.GLOBAL else None

    # Notions first: exercises and flashcards refer to them by key.
    notion_ids: dict[str, uuid.UUID] = {}
    created_notions: list[str] = []
    wanted_notions = output.notions[: count if job.kind == AIJobKind.NOTIONS else 20]
    for generated_notion in wanted_notions:
        notion, created = await notions.find_or_create(
            session,
            school_id=school_id,
            language_code=course.language_code,
            kind=NotionKind(generated_notion.kind),
            front=generated_notion.front,
            back=generated_notion.back,
            explanation=generated_notion.explanation_fr or None,
            examples=[],
            cefr_level=generated_notion.cefr_level or course.cefr_level,
            base_difficulty=generated_notion.base_difficulty,
            created_by=job.requested_by,
        )
        notion_ids[generated_notion.key.casefold()] = notion.id
        if created:
            created_notions.append(str(notion.id))

    position = int(
        await session.scalar(
            select(func.coalesce(func.max(Exercise.position), -1)).where(
                Exercise.lesson_id == lesson.id
            )
        )
        or 0
    )
    created_exercises: list[str] = []
    seen: set[str] = set()

    async def add(
        kind: str,
        prompt: dict[str, Any],
        key: dict[str, Any],
        *,
        usage: ExerciseUsage,
        skill: Skill,
        difficulty: int,
        excerpt: str | None,
        keys: list[str],
        index: int,
    ) -> None:
        nonlocal position
        try:
            prompt, key = validate_exercise(kind, prompt, key)
        except ExerciseSpecError as exc:
            rejected.append({"index": index, "reason": "invalid_format", "detail": str(exc)[:200]})
            return
        fingerprint = json.dumps([kind, prompt], sort_keys=True)
        if fingerprint in seen:
            rejected.append({"index": index, "reason": "duplicate"})
            return
        seen.add(fingerprint)
        position += 1
        exercise = Exercise(
            id=uuid7(),
            lesson_id=lesson.id,
            school_id=lesson.school_id,
            usage=usage,
            type=ExerciseType(kind),
            skill=skill,
            prompt=prompt,
            answer_key=key,
            difficulty=difficulty,
            points=1,
            origin=ExerciseOrigin.AI_GENERATED,
            review_status=ReviewStatus.DRAFT,
            position=position,
            source_excerpt=excerpt,
        )
        session.add(exercise)
        await session.flush()
        for notion_id in dict.fromkeys(
            notion_ids[k.casefold()] for k in keys if k.casefold() in notion_ids
        ):
            session.add(
                ExerciseNotion(
                    exercise_id=exercise.id, notion_id=notion_id, school_id=lesson.school_id
                )
            )
        created_exercises.append(str(exercise.id))

    if job.kind == AIJobKind.EXERCISES:
        allowed_types = set(params.get("types") or [])
        for index, item in enumerate(output.exercises):
            if len(created_exercises) >= count:
                break
            if item.type not in allowed_types:
                rejected.append({"index": index, "reason": "type_not_requested"})
                continue
            if not anchored(item.source_excerpt, source):
                rejected.append({"index": index, "reason": "not_anchored"})
                continue
            await add(
                item.type,
                item.prompt,
                item.answer_key,
                usage=ExerciseUsage(params.get("usage", "practice")),
                skill=Skill(params["skill"]) if params.get("skill") else Skill(item.skill),
                difficulty=item.difficulty,
                excerpt=item.source_excerpt,
                keys=item.notion_keys,
                index=index,
            )
    elif job.kind == AIJobKind.FLASHCARDS:
        for index, card in enumerate(output.flashcards):
            if len(created_exercises) >= count:
                break
            answer: dict[str, Any] = {"back": card.back}
            if card.example:
                answer["example"] = card.example
            await add(
                "flashcard",
                {"front": card.front},
                answer,
                usage=ExerciseUsage.PRACTICE,
                skill=Skill.VOCABULARY,
                difficulty=2,
                excerpt=card.example,
                keys=[card.notion_key],
                index=index,
            )
    await session.flush()
    return {
        "created_exercise_ids": created_exercises,
        "created_notion_ids": created_notions,
        "rejected_items": rejected[:50],
        "warnings": output.warnings[:10],
    }
