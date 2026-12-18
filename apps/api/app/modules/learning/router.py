"""Parcours 1 endpoints for learners (Phase 8, API_SPEC §3.13). Role `student` only; every
use case re-checks that the lesson is visible and open for this learner (404 / 423)."""

import uuid

from fastapi import APIRouter, Response, status

from app.core.authz import DbSession, Student
from app.modules.learning import practice

router = APIRouter(prefix="/learning", tags=["learning"])


@router.post("/exercises/{exercise_id}/answer", response_model=practice.AnswerResult)
async def answer_exercise(
    exercise_id: uuid.UUID, body: practice.AnswerIn, principal: Student, session: DbSession
) -> practice.AnswerResult:
    return await practice.answer_exercise(session, principal, exercise_id, body)


@router.post(
    "/lessons/{lesson_id}/assessment",
    response_model=practice.AssessmentOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "An unfinished attempt is resumed"}},
)
async def start_assessment(
    lesson_id: uuid.UUID, principal: Student, session: DbSession, response: Response
) -> practice.AssessmentOut:
    out, created = await practice.start_assessment(session, principal, lesson_id)
    if not created:
        response.status_code = status.HTTP_200_OK
    return out


@router.post("/assessment-attempts/{attempt_id}/submit", response_model=practice.SubmitResult)
async def submit_assessment(
    attempt_id: uuid.UUID, body: practice.SubmitIn, principal: Student, session: DbSession
) -> practice.SubmitResult:
    return await practice.submit_assessment(session, principal, attempt_id, body)


@router.post("/lessons/{lesson_id}/complete", response_model=practice.CompleteOut)
async def complete_lesson(
    lesson_id: uuid.UUID, principal: Student, session: DbSession
) -> practice.CompleteOut:
    return await practice.complete_lesson(session, principal, lesson_id)


@router.get("/lessons/{lesson_id}/reinforcement", response_model=practice.ReinforcementOut)
async def reinforcement(
    lesson_id: uuid.UUID, principal: Student, session: DbSession
) -> practice.ReinforcementOut:
    return await practice.reinforcement(session, principal, lesson_id)


@router.post(
    "/lessons/{lesson_id}/ai-practice",
    response_model=practice.AIPracticeOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_ai_practice(
    lesson_id: uuid.UUID, body: practice.AIPracticeIn, principal: Student, session: DbSession
) -> practice.AIPracticeOut:
    return await practice.create_ai_practice(session, principal, lesson_id, body)


@router.post("/ai-practice/{item_id}/answer", response_model=practice.AnswerResult)
async def answer_ai_practice(
    item_id: uuid.UUID,
    body: practice.AIPracticeAnswerIn,
    principal: Student,
    session: DbSession,
) -> practice.AnswerResult:
    return await practice.answer_ai_practice(session, principal, item_id, body)
