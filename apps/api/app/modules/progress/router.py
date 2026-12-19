"""Level proposals (Phase 11, API_SPEC §3.19, §21, DEC-012/021). Role `student` only; a
learner only ever reaches their own proposals and languages (otherwise 404)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.core.authz import DbSession, Student
from app.modules.progress import dashboard, overview, service

router = APIRouter(prefix="/progress", tags=["progress"])
history_router = APIRouter(prefix="/history", tags=["progress"])

Lang = Annotated[str, Path(min_length=2, max_length=8, pattern=r"^[a-z]{2,3}$")]


@router.get("/level-proposals", response_model=list[service.LevelProposalOut])
async def level_proposals(principal: Student, session: DbSession) -> list[service.LevelProposalOut]:
    return await service.pending(session, principal)


@router.post("/level-proposals/{proposal_id}/accept", response_model=service.LevelStateOut)
async def accept(
    proposal_id: uuid.UUID, body: service.AcceptIn, principal: Student, session: DbSession
) -> service.LevelStateOut:
    return await service.accept(session, principal, proposal_id, body)


@router.post("/level-proposals/{proposal_id}/decline", status_code=204)
async def decline(proposal_id: uuid.UUID, principal: Student, session: DbSession) -> Response:
    await service.decline(session, principal, proposal_id)
    return Response(status_code=204)


@router.get("/overview", response_model=overview.ProgressOverviewOut)
async def progress_overview(principal: Student, session: DbSession) -> overview.ProgressOverviewOut:
    return await overview.overview(session, principal)


@router.get("/dashboard", response_model=dashboard.DashboardOut)
async def learner_dashboard(principal: Student, session: DbSession) -> dashboard.DashboardOut:
    """Home page of the learner (REQ-GEN-007): next lesson, notions at risk, reviews due today
    and a recommended situation, per language."""
    return await dashboard.dashboard(session, principal)


@router.get("/{lang}", response_model=overview.LanguageDetailOut)
async def progress_language(
    lang: Lang, principal: Student, session: DbSession
) -> overview.LanguageDetailOut:
    return await overview.language_detail(session, principal, lang)


@history_router.get("", response_model=overview.HistoryPage)
async def history(
    principal: Student,
    session: DbSession,
    language: Annotated[str | None, Query(pattern=r"^[a-z]{2,3}$")] = None,
    type: Annotated[list[overview.HistoryType] | None, Query()] = None,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> overview.HistoryPage:
    return await overview.history(
        session,
        principal,
        language=language,
        types=list(type) if type else None,
        cursor=cursor,
        limit=limit,
    )


@router.get("/{lang}/level", response_model=service.LevelStateOut)
async def level(lang: Lang, principal: Student, session: DbSession) -> service.LevelStateOut:
    return await service.level_state(session, principal, lang)


@router.get("/{lang}/level-history", response_model=list[service.LevelChangeOut])
async def level_history(
    lang: Lang, principal: Student, session: DbSession
) -> list[service.LevelChangeOut]:
    return await service.level_history(session, principal, lang)


@router.delete("/{lang}/reinforcement", status_code=204)
async def stop_reinforcement(lang: Lang, principal: Student, session: DbSession) -> Response:
    await service.stop_reinforcement(session, principal, lang)
    return Response(status_code=204)
