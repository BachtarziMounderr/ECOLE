"""Offline package and synchronisation (§34, API_SPEC §3.15-3.16). Role `student` only; a
learner only ever downloads and replays their own data."""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.core.authz import DbSession, Student
from app.core.rate_limit import hit
from app.modules.offline import service

router = APIRouter(tags=["offline"])

Lang = Annotated[str, Path(min_length=2, max_length=8, pattern=r"^[a-z]{2,3}$")]


@router.get("/memory/{lang}/offline-package", response_model=service.OfflinePackage)
async def offline_package(
    lang: Lang, principal: Student, session: DbSession
) -> service.OfflinePackage:
    await hit("offline_package", str(principal.user_id), limit=60, window_seconds=3600)
    return await service.package(session, principal, lang)


@router.post("/sync", response_model=service.SyncOut)
async def sync(body: service.SyncIn, principal: Student, session: DbSession) -> service.SyncOut:
    await hit("offline_sync", str(principal.user_id), limit=120, window_seconds=3600)
    await hit(
        "offline_sync_events",
        str(principal.user_id),
        limit=service.EVENTS_PER_HOUR,
        window_seconds=3600,
        cost=max(len(body.events), 1),
    )
    return await service.sync(session, principal, body)


@router.get("/sync/changes", response_model=service.ChangesOut)
async def changes(
    principal: Student,
    session: DbSession,
    since: Annotated[int, Query(ge=0)] = 0,
    language: Annotated[str | None, Query(pattern=r"^[a-z]{2,3}$")] = None,
) -> service.ChangesOut:
    return await service.changes(session, principal, since, language)
