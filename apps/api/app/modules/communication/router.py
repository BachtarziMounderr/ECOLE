"""Parcours 2 endpoints (Phase 10, API_SPEC §3.17). Role `student` only: a learner only ever
reaches their own conversations (otherwise 404); staff have no route here (DEC-007)."""

import uuid
from typing import Annotated

import structlog
from fastapi import APIRouter, Path, Response

from app.core.authz import DbSession, Student
from app.core.jobs import enqueue
from app.modules.communication import service

log = structlog.get_logger()
router = APIRouter(prefix="/communication", tags=["communication"])

Lang = Annotated[str, Path(min_length=2, max_length=8, pattern=r"^[a-z]{2,3}$")]


@router.get("/{lang}", response_model=service.OverviewOut)
async def overview(lang: Lang, principal: Student, session: DbSession) -> service.OverviewOut:
    return await service.overview(session, principal, lang)


@router.get("/{lang}/conversations", response_model=list[service.ConversationListItem])
async def history(
    lang: Lang, principal: Student, session: DbSession
) -> list[service.ConversationListItem]:
    await service.learner_language(session, principal, lang)
    return await service.history(session, principal, lang, limit=50)


@router.post("/{lang}/conversations", response_model=service.ConversationOut, status_code=201)
async def start(
    lang: Lang, body: service.StartIn, principal: Student, session: DbSession
) -> service.ConversationOut:
    return await service.start(session, principal, lang, body)


@router.get("/conversations/{conversation_id}", response_model=service.ConversationOut)
async def detail(
    conversation_id: uuid.UUID, principal: Student, session: DbSession
) -> service.ConversationOut:
    return await service.detail(session, principal, conversation_id)


@router.post("/conversations/{conversation_id}/messages", response_model=service.TurnOut)
async def send(
    conversation_id: uuid.UUID, body: service.TurnIn, principal: Student, session: DbSession
) -> service.TurnOut:
    out, needs_summary = await service.send(session, principal, conversation_id, body)
    if needs_summary:
        # The worker reads the conversation in its own transaction: commit first.
        await session.commit()
        try:
            await enqueue("summarize_conversation", str(conversation_id))
        except Exception:  # the summary is an optimisation: the turn has succeeded
            log.warning("summary_enqueue_failed", conversation_id=str(conversation_id))
    return out


@router.post("/conversations/{conversation_id}/end", response_model=service.ConversationOut)
async def end(
    conversation_id: uuid.UUID, principal: Student, session: DbSession
) -> service.ConversationOut:
    return await service.end(session, principal, conversation_id)


@router.post(
    "/conversations/{conversation_id}/messages/{message_id}/expressions/{index}/memorize",
    response_model=service.MemorizedOut,
)
async def memorize(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    index: Annotated[int, Path(ge=0, le=9)],
    principal: Student,
    session: DbSession,
) -> service.MemorizedOut:
    return await service.memorize(session, principal, conversation_id, message_id, index)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def remove(conversation_id: uuid.UUID, principal: Student, session: DbSession) -> Response:
    await service.remove(session, principal, conversation_id)
    return Response(status_code=204)
