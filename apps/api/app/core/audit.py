"""Append-only audit trail of sensitive operations (SECURITY.md)."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.modules.platform.models import AuditLog


async def audit(
    session: AsyncSession,
    action: str,
    *,
    actor_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    school_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
    ip_hash: str | None = None,
) -> None:
    """Never put secrets, passwords, tokens or conversation content in metadata."""
    session.add(
        AuditLog(
            id=uuid7(),
            actor_id=actor_id,
            actor_role=actor_role,
            school_id=school_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            metadata_=metadata or {},
            ip_hash=ip_hash,
            # Client-side timestamp: no INSERT ... RETURNING, which would require read
            # access to audit_logs (teachers and learners have none).
            created_at=utcnow(),
        )
    )
