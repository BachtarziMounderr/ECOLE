"""Memorisation endpoints (Phase 9, API_SPEC §3.15). Role `student` only; a learner only ever
reaches their own notions, in one of their languages (otherwise 404)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.core.authz import DbSession, Student
from app.core.pagination import Cursor, Limit, Page
from app.modules.content.models import NotionKind
from app.modules.memory import service
from app.modules.memory.models import NotionStatus

router = APIRouter(prefix="/memory", tags=["memory"])

Lang = Annotated[str, Path(min_length=2, max_length=8, pattern=r"^[a-z]{2,3}$")]


@router.get("/{lang}/due", response_model=service.DueOut)
async def due(
    lang: Lang,
    principal: Student,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> service.DueOut:
    return await service.due(session, principal, lang, limit)


@router.post("/reviews", response_model=service.ReviewOut)
async def review(
    body: service.ReviewIn, principal: Student, session: DbSession
) -> service.ReviewOut:
    return await service.review(session, principal, body)


@router.get("/{lang}/notions", response_model=Page[service.CardOut])
async def notions(
    lang: Lang,
    principal: Student,
    session: DbSession,
    status: NotionStatus | None = None,
    kind: NotionKind | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> Page[service.CardOut]:
    return await service.notions(
        session, principal, lang, status=status, kind=kind, q=q, limit=limit, cursor=cursor
    )


@router.get("/notions/{notion_id}", response_model=service.NotionDetailOut)
async def detail(
    notion_id: uuid.UUID, principal: Student, session: DbSession
) -> service.NotionDetailOut:
    return await service.detail(session, principal, notion_id)


@router.patch("/notions/{notion_id}", response_model=service.NotionStateOut)
async def set_status(
    notion_id: uuid.UUID, body: service.StatusPatch, principal: Student, session: DbSession
) -> service.NotionStateOut:
    return await service.set_status(session, principal, notion_id, body)


@router.get("/{lang}/forgetting-curve", response_model=service.CurveOut)
async def curve(lang: Lang, principal: Student, session: DbSession) -> service.CurveOut:
    return await service.curve(session, principal, lang)
