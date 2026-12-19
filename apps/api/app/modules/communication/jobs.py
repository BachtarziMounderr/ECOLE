"""Background jobs of Parcours 2: rolling summary (DEC-037) and retention purge (DEC-042)."""

import uuid
from typing import Any

from app.core.clock import utcnow
from app.core.db import get_session_factory
from app.core.rls import set_rls_context
from app.modules.communication import service


async def summarize_conversation(_ctx: dict[str, Any], conversation_id: str) -> str:
    async with get_session_factory()() as session, session.begin():
        await set_rls_context(session, role="system")
        return await service.summarize(session, uuid.UUID(conversation_id))


async def purge_conversations(_ctx: dict[str, Any]) -> int:
    async with get_session_factory()() as session, session.begin():
        await set_rls_context(session, role="system")
        return await service.purge(session, utcnow().date())
