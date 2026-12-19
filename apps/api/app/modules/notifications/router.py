"""Notification endpoints (§33, API_SPEC §3.22). Every authenticated user has a notification
centre; reminders themselves are only created for learners."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.core.authz import CurrentPrincipal, DbSession
from app.core.pagination import Cursor, Limit, Page
from app.modules.notifications import service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=Page[service.NotificationOut])
async def list_notifications(
    principal: CurrentPrincipal,
    session: DbSession,
    unread: Annotated[bool, Query()] = False,
    limit: Limit = 20,
    cursor: Cursor = None,
) -> Page[service.NotificationOut]:
    return await service.list_notifications(
        session, principal, unread=unread, limit=limit, cursor=cursor
    )


@router.get("/unread-count", response_model=service.UnreadOut)
async def unread_count(principal: CurrentPrincipal, session: DbSession) -> service.UnreadOut:
    return await service.unread_count(session, principal)


@router.post("/read-all", status_code=204)
async def read_all(principal: CurrentPrincipal, session: DbSession) -> Response:
    await service.mark_all_read(session, principal)
    return Response(status_code=204)


@router.post("/{notification_id}/read", status_code=204)
async def read(
    notification_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession
) -> Response:
    await service.mark_read(session, principal, notification_id)
    return Response(status_code=204)


@router.get("/preferences", response_model=service.PreferencesOut)
async def get_preferences(
    principal: CurrentPrincipal, session: DbSession
) -> service.PreferencesOut:
    return await service.preferences(session, principal)


@router.put("/preferences", response_model=service.PreferencesOut)
async def put_preferences(
    body: service.PreferencesIn, principal: CurrentPrincipal, session: DbSession
) -> service.PreferencesOut:
    return await service.save_preferences(session, principal, body)


@router.get("/vapid-public-key", response_model=service.PublicKeyOut)
async def vapid_public_key(_principal: CurrentPrincipal) -> service.PublicKeyOut:
    return service.public_key()


@router.post("/push-subscriptions", status_code=204)
async def subscribe(
    body: service.SubscriptionIn, principal: CurrentPrincipal, session: DbSession
) -> Response:
    await service.subscribe(session, principal, body)
    return Response(status_code=204)


@router.post("/push-subscriptions/remove", status_code=204)
async def unsubscribe(
    body: service.EndpointIn, principal: CurrentPrincipal, session: DbSession
) -> Response:
    await service.unsubscribe(session, principal, body)
    return Response(status_code=204)
