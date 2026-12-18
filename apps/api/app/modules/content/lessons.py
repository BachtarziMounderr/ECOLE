"""Lessons, content blocks and exercises (REQ-CNT-006, 011, 015 to 019)."""

import uuid
from collections import defaultdict
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.errors import AppError
from app.core.ids import uuid7
from app.domain.exercises import ExerciseSpecError, validate_exercise
from app.modules.content import access, courses, documents
from app.modules.content.models import (
    BlockKind,
    ContentScope,
    Course,
    Exercise,
    ExerciseNotion,
    ExerciseOrigin,
    ExerciseUsage,
    Lesson,
    LessonBlock,
    Notion,
    PublicationStatus,
    ReviewStatus,
)
from app.modules.content.schemas import (
    BLOCK_BODIES,
    BlockIn,
    BlockOut,
    BlockPatch,
    BulkPublishIn,
    DocumentBody,
    ExerciseIn,
    ExerciseOut,
    ExercisePatch,
    LessonCreate,
    LessonDetail,
    LessonPatch,
    NotionRef,
    OrderIn,
)


def _writable(course: Course) -> None:
    if course.status == PublicationStatus.ARCHIVED:
        raise AppError(409, "course_archived", "Ce cours est archivé.")


def _invalid(exc: ExerciseSpecError) -> AppError:
    return AppError(
        422,
        "invalid_exercise",
        "L'exercice ne respecte pas le format de son type.",
        errors=[
            {"field": ".".join(map(str, e["loc"])), "code": "invalid", "message": str(e["msg"])}
            for e in exc.errors
        ]
        or [{"field": "", "code": "invalid", "message": str(exc)}],
    )


async def _next_position(session: AsyncSession, column: Any, parent: Any) -> int:
    value = await session.scalar(select(func.max(column)).where(parent))
    return 0 if value is None else int(value) + 1


# --- lessons ------------------------------------------------------------------------------


async def lesson_detail(
    session: AsyncSession, principal: Principal, lesson: Lesson, course: Course
) -> LessonDetail:
    (summary,) = await courses.lesson_summaries(session, [lesson])
    blocks = list(
        (
            await session.execute(
                select(LessonBlock)
                .where(LessonBlock.lesson_id == lesson.id)
                .order_by(LessonBlock.position, LessonBlock.id)
            )
        ).scalars()
    )
    exercises = list(
        (
            await session.execute(
                select(Exercise)
                .where(Exercise.lesson_id == lesson.id)
                .order_by(Exercise.position, Exercise.id)
            )
        ).scalars()
    )
    return LessonDetail(
        **summary.model_dump(),
        course_id=course.id,
        can_edit=access.can_edit(principal, course),
        blocks=[_block_out(b) for b in blocks],
        exercises=await exercise_outs(session, exercises),
    )


async def get_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> LessonDetail:
    lesson, course = await access.readable_lesson(session, principal, lesson_id)
    return await lesson_detail(session, principal, lesson, course)


async def create_lesson(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID, body: LessonCreate
) -> LessonDetail:
    course = await access.editable_course(session, principal, course_id)
    _writable(course)
    if body.position is None:
        position = await _next_position(session, Lesson.position, Lesson.course_id == course.id)
    else:
        position = body.position
        await session.execute(
            update(Lesson)
            .where(Lesson.course_id == course.id, Lesson.position >= position)
            .values(position=Lesson.position + 1)
        )
    lesson = Lesson(
        id=uuid7(),
        course_id=course.id,
        school_id=course.school_id,
        position=position,
        title=body.title,
        objective=body.objective,
        estimated_minutes=body.estimated_minutes,
        status=PublicationStatus.DRAFT,
    )
    session.add(lesson)
    await session.flush()
    await session.refresh(lesson)
    return await lesson_detail(session, principal, lesson, course)


async def patch_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, body: LessonPatch
) -> LessonDetail:
    lesson, course = await access.editable_lesson(session, principal, lesson_id)
    _writable(course)
    fields = body.model_fields_set
    if "title" in fields and body.title is not None:
        lesson.title = body.title
    if "objective" in fields and body.objective is not None:
        lesson.objective = body.objective
    if "estimated_minutes" in fields:
        lesson.estimated_minutes = body.estimated_minutes
    await session.flush()
    await session.refresh(lesson)
    return await lesson_detail(session, principal, lesson, course)


async def delete_lesson(session: AsyncSession, principal: Principal, lesson_id: uuid.UUID) -> None:
    """A draft lesson was never shown to a learner: it is deleted. A published one is archived,
    so the results that reference it survive (REQ-CNT-016)."""
    lesson, course = await access.editable_lesson(session, principal, lesson_id)
    _writable(course)
    if lesson.status == PublicationStatus.DRAFT:
        await session.delete(lesson)
    else:
        lesson.status = PublicationStatus.ARCHIVED


async def _reorder(
    session: AsyncSession, current: dict[uuid.UUID, object], wanted: list[uuid.UUID]
) -> None:
    if len(set(wanted)) != len(wanted) or set(wanted) != set(current):
        raise AppError(
            422, "order_mismatch", "La liste doit contenir chaque élément exactement une fois."
        )
    for position, item_id in enumerate(wanted):
        current[item_id].position = position  # type: ignore[attr-defined]
    await session.flush()


async def reorder_lessons(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID, body: OrderIn
) -> None:
    course = await access.editable_course(session, principal, course_id)
    _writable(course)
    lessons = (
        await session.execute(
            select(Lesson).where(
                Lesson.course_id == course.id, Lesson.status != PublicationStatus.ARCHIVED
            )
        )
    ).scalars()
    await _reorder(session, {lesson.id: lesson for lesson in lessons}, body.ids)


# --- blocks -------------------------------------------------------------------------------


def _block_out(block: LessonBlock) -> BlockOut:
    return BlockOut(
        id=block.id,
        lesson_id=block.lesson_id,
        position=block.position,
        kind=block.kind,
        body=block.body,
    )


async def _block_body(
    session: AsyncSession,
    principal: Principal,
    course: Course,
    kind: BlockKind,
    body: dict[str, object],
) -> dict[str, object]:
    try:
        parsed = BLOCK_BODIES[kind].model_validate(body)
    except ValidationError as exc:
        raise AppError(
            422,
            "invalid_block",
            "Le contenu du bloc est invalide.",
            errors=[
                {
                    "field": ".".join(["body", *map(str, e["loc"])]),
                    "code": str(e["type"]),
                    "message": str(e["msg"]),
                }
                for e in exc.errors(include_url=False, include_context=False, include_input=False)
            ],
        ) from None
    if isinstance(parsed, DocumentBody):
        await documents.usable_in_course(session, principal, course, parsed.document_id)
    return parsed.model_dump(mode="json", exclude_none=True)


async def create_block(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, body: BlockIn
) -> BlockOut:
    lesson, course = await access.editable_lesson(session, principal, lesson_id)
    _writable(course)
    content = await _block_body(session, principal, course, body.kind, body.body)
    if body.position is None:
        position = await _next_position(
            session, LessonBlock.position, LessonBlock.lesson_id == lesson.id
        )
    else:
        position = body.position
        await session.execute(
            update(LessonBlock)
            .where(LessonBlock.lesson_id == lesson.id, LessonBlock.position >= position)
            .values(position=LessonBlock.position + 1)
        )
    block = LessonBlock(
        id=uuid7(),
        lesson_id=lesson.id,
        school_id=lesson.school_id,
        position=position,
        kind=body.kind,
        body=content,
    )
    session.add(block)
    await session.flush()
    return _block_out(block)


async def patch_block(
    session: AsyncSession, principal: Principal, block_id: uuid.UUID, body: BlockPatch
) -> BlockOut:
    block, _, course = await access.editable_block(session, principal, block_id)
    _writable(course)
    block.body = await _block_body(session, principal, course, block.kind, body.body)
    await session.flush()
    return _block_out(block)


async def delete_block(session: AsyncSession, principal: Principal, block_id: uuid.UUID) -> None:
    block, _, course = await access.editable_block(session, principal, block_id)
    _writable(course)
    await session.delete(block)


async def reorder_blocks(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, body: OrderIn
) -> None:
    lesson, course = await access.editable_lesson(session, principal, lesson_id)
    _writable(course)
    blocks = (
        await session.execute(select(LessonBlock).where(LessonBlock.lesson_id == lesson.id))
    ).scalars()
    await _reorder(session, {block.id: block for block in blocks}, body.ids)


# --- exercises ----------------------------------------------------------------------------


async def exercise_outs(session: AsyncSession, exercises: list[Exercise]) -> list[ExerciseOut]:
    notions: dict[uuid.UUID, list[NotionRef]] = defaultdict(list)
    if exercises:
        rows = await session.execute(
            select(ExerciseNotion.exercise_id, Notion)
            .join(Notion, Notion.id == ExerciseNotion.notion_id)
            .where(ExerciseNotion.exercise_id.in_([e.id for e in exercises]))
            .order_by(Notion.front)
        )
        for exercise_id, notion in rows.all():
            notions[exercise_id].append(
                NotionRef(id=notion.id, kind=notion.kind, front=notion.front, back=notion.back)
            )
    return [
        ExerciseOut(
            id=e.id,
            lesson_id=e.lesson_id,
            usage=e.usage,
            type=e.type,
            skill=e.skill,
            prompt=e.prompt,
            answer_key=e.answer_key,
            difficulty=e.difficulty,
            points=e.points,
            origin=e.origin,
            review_status=e.review_status,
            position=e.position,
            source_excerpt=e.source_excerpt,
            notions=notions.get(e.id, []),
        )
        for e in exercises
    ]


async def usable_notions(
    session: AsyncSession, course: Course, notion_ids: list[uuid.UUID]
) -> list[uuid.UUID]:
    """Notions an exercise of this course may reference: same language; global ones, or the
    course's school's own. Never a learner's personal notion."""
    wanted = list(dict.fromkeys(notion_ids))
    if not wanted:
        return []
    stmt = select(Notion.id).where(
        Notion.id.in_(wanted),
        Notion.language_code == course.language_code,
        Notion.owner_id.is_(None),
    )
    if course.scope == ContentScope.GLOBAL:
        stmt = stmt.where(Notion.school_id.is_(None))
    else:
        stmt = stmt.where((Notion.school_id.is_(None)) | (Notion.school_id == course.school_id))
    found = set((await session.execute(stmt)).scalars())
    if missing := [str(i) for i in wanted if i not in found]:
        raise AppError(
            422,
            "unknown_notion",
            "Notion introuvable pour ce cours.",
            errors=[{"field": "notion_ids", "code": "unknown", "message": m} for m in missing],
        )
    return wanted


async def _set_notions(
    session: AsyncSession, exercise: Exercise, notion_ids: list[uuid.UUID]
) -> None:
    await session.execute(delete(ExerciseNotion).where(ExerciseNotion.exercise_id == exercise.id))
    for notion_id in notion_ids:
        session.add(
            ExerciseNotion(
                exercise_id=exercise.id, notion_id=notion_id, school_id=exercise.school_id
            )
        )
    await session.flush()


async def _notion_count(session: AsyncSession, exercise_id: uuid.UUID) -> int:
    return int(
        await session.scalar(select(func.count()).where(ExerciseNotion.exercise_id == exercise_id))
        or 0
    )


NOTION_REQUIRED = (
    "notion_required",
    "Un exercice d'évaluation doit être rattaché à au moins une notion.",
)


async def _require_notions(session: AsyncSession, exercise: Exercise) -> None:
    """REQ-CNT-018: a published assessment exercise is tied to at least one notion, the basis
    of targeted reinforcement."""
    if (
        exercise.usage == ExerciseUsage.ASSESSMENT
        and exercise.review_status == ReviewStatus.PUBLISHED
        and await _notion_count(session, exercise.id) == 0
    ):
        raise AppError(409, *NOTION_REQUIRED)


async def create_exercise(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, body: ExerciseIn
) -> ExerciseOut:
    lesson, course = await access.editable_lesson(session, principal, lesson_id)
    _writable(course)
    try:
        prompt, key = validate_exercise(body.type.value, body.prompt, body.answer_key)
    except ExerciseSpecError as exc:
        raise _invalid(exc) from None
    notion_ids = await usable_notions(session, course, body.notion_ids)
    exercise = Exercise(
        id=uuid7(),
        lesson_id=lesson.id,
        school_id=lesson.school_id,
        usage=ExerciseUsage(body.usage),
        type=body.type,
        skill=body.skill,
        prompt=prompt,
        answer_key=key,
        difficulty=body.difficulty,
        points=body.points,
        origin=ExerciseOrigin.MANUAL,
        review_status=ReviewStatus.DRAFT,
        position=await _next_position(session, Exercise.position, Exercise.lesson_id == lesson.id),
    )
    session.add(exercise)
    await session.flush()
    await _set_notions(session, exercise, notion_ids)
    await session.refresh(exercise)
    (out,) = await exercise_outs(session, [exercise])
    return out


async def patch_exercise(
    session: AsyncSession, principal: Principal, exercise_id: uuid.UUID, body: ExercisePatch
) -> ExerciseOut:
    exercise, _, course = await access.editable_exercise(session, principal, exercise_id)
    _writable(course)
    if exercise.review_status == ReviewStatus.ARCHIVED:
        raise AppError(409, "exercise_archived", "Cet exercice est archivé.")
    fields = body.model_fields_set
    if "prompt" in fields or "answer_key" in fields:
        try:
            prompt, key = validate_exercise(
                exercise.type.value,
                body.prompt if body.prompt is not None else exercise.prompt,
                body.answer_key if body.answer_key is not None else exercise.answer_key,
            )
        except ExerciseSpecError as exc:
            raise _invalid(exc) from None
        exercise.prompt, exercise.answer_key = prompt, key
    if body.usage is not None:
        exercise.usage = ExerciseUsage(body.usage)
    if body.skill is not None:
        exercise.skill = body.skill
    if body.difficulty is not None:
        exercise.difficulty = body.difficulty
    if body.points is not None:
        exercise.points = body.points
    await _require_notions(session, exercise)
    await session.flush()
    await session.refresh(exercise)
    (out,) = await exercise_outs(session, [exercise])
    return out


async def delete_exercise(
    session: AsyncSession, principal: Principal, exercise_id: uuid.UUID
) -> None:
    exercise, _, course = await access.editable_exercise(session, principal, exercise_id)
    _writable(course)
    if exercise.review_status == ReviewStatus.DRAFT:
        await session.delete(exercise)
    else:
        exercise.review_status = ReviewStatus.ARCHIVED


async def _publish(session: AsyncSession, exercise: Exercise) -> None:
    if exercise.review_status == ReviewStatus.ARCHIVED:
        raise AppError(409, "exercise_archived", "Cet exercice est archivé.")
    exercise.review_status = ReviewStatus.PUBLISHED
    await _require_notions(session, exercise)


async def publish_exercise(
    session: AsyncSession, principal: Principal, exercise_id: uuid.UUID
) -> ExerciseOut:
    exercise, _, course = await access.editable_exercise(session, principal, exercise_id)
    _writable(course)
    await _publish(session, exercise)
    await session.flush()
    await session.refresh(exercise)
    (out,) = await exercise_outs(session, [exercise])
    return out


async def publish_exercises(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, body: BulkPublishIn
) -> list[ExerciseOut]:
    """Publish reviewed drafts together (DEC-026); all or nothing."""
    lesson, course = await access.editable_lesson(session, principal, lesson_id)
    _writable(course)
    wanted = list(dict.fromkeys(body.exercise_ids))
    exercises = list(
        (
            await session.execute(
                select(Exercise).where(Exercise.id.in_(wanted), Exercise.lesson_id == lesson.id)
            )
        ).scalars()
    )
    if len(exercises) != len(wanted):
        raise AppError(404, "resource_not_found", "Exercice introuvable dans cette leçon.")
    for exercise in exercises:
        await _publish(session, exercise)
    await session.flush()
    for exercise in exercises:
        await session.refresh(exercise)
    return await exercise_outs(session, sorted(exercises, key=lambda e: e.position))


async def set_exercise_notions(
    session: AsyncSession, principal: Principal, exercise_id: uuid.UUID, notion_ids: list[uuid.UUID]
) -> ExerciseOut:
    exercise, _, course = await access.editable_exercise(session, principal, exercise_id)
    _writable(course)
    await _set_notions(session, exercise, await usable_notions(session, course, notion_ids))
    await _require_notions(session, exercise)
    (out,) = await exercise_outs(session, [exercise])
    return out
