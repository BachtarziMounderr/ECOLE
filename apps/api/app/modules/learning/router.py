"""Parcours 1 endpoints for learners (Phase 8, API_SPEC §3.13). Role `student` only; every
use case re-checks that the lesson is visible and open for this learner (404 / 423)."""

import uuid

from fastapi import APIRouter, Response, status

from app.core.authz import DbSession, Student
from app.modules.learning import onboarding, practice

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


# --- languages and placement test (Phase 7, API_SPEC §3.12) --------------------------------


@router.get("/languages", response_model=onboarding.LanguagesOut)
async def list_languages(principal: Student, session: DbSession) -> onboarding.LanguagesOut:
    return await onboarding.list_languages(session, principal)


@router.post(
    "/languages",
    response_model=onboarding.LearnerLanguageOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_language(
    body: onboarding.LanguageIn, principal: Student, session: DbSession
) -> onboarding.LearnerLanguageOut:
    return await onboarding.add_language(session, principal, body)


@router.patch("/languages/{code}", response_model=onboarding.LearnerLanguageOut)
async def update_language(
    code: str, body: onboarding.LanguagePatch, principal: Student, session: DbSession
) -> onboarding.LearnerLanguageOut:
    return await onboarding.update_language(session, principal, code, body)


@router.delete("/languages/{code}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_language(code: str, principal: Student, session: DbSession) -> None:
    await onboarding.archive_language(session, principal, code)


@router.post(
    "/languages/{code}/placement",
    response_model=onboarding.PlacementOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "A test in progress is resumed"}},
)
async def start_placement(
    code: str,
    body: onboarding.PlacementStart,
    principal: Student,
    session: DbSession,
    response: Response,
) -> onboarding.PlacementOut:
    out, created = await onboarding.start_placement(session, principal, code, body)
    if not created:
        response.status_code = status.HTTP_200_OK
    return out


@router.get("/placement/{session_id}", response_model=onboarding.PlacementOut)
async def get_placement(
    session_id: uuid.UUID, principal: Student, session: DbSession
) -> onboarding.PlacementOut:
    return await onboarding.get_placement(session, principal, session_id)


@router.post("/placement/{session_id}/answers", response_model=onboarding.PlacementOut)
async def answer_placement(
    session_id: uuid.UUID,
    body: onboarding.PlacementAnswersIn,
    principal: Student,
    session: DbSession,
) -> onboarding.PlacementOut:
    return await onboarding.answer_block(session, principal, session_id, body)


@router.post("/placement/{session_id}/abandon", status_code=status.HTTP_204_NO_CONTENT)
async def abandon_placement(session_id: uuid.UUID, principal: Student, session: DbSession) -> None:
    await onboarding.abandon_placement(session, principal, session_id)


@router.post("/placement/{session_id}/accept", response_model=onboarding.LearnerLanguageOut)
async def accept_placement(
    session_id: uuid.UUID, principal: Student, session: DbSession
) -> onboarding.LearnerLanguageOut:
    return await onboarding.accept_placement(session, principal, session_id)
