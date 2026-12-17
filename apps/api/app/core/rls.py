"""Per-transaction PostgreSQL session variables consumed by RLS policies (DEC-030)."""

import uuid
from collections.abc import Iterable
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

DbRole = Literal["system", "super_admin", "school_admin", "teacher", "student", "anonymous"]


async def set_rls_context(
    session: AsyncSession,
    *,
    role: DbRole,
    user_id: uuid.UUID | None = None,
    school_id: uuid.UUID | None = None,
    student_school_ids: Iterable[uuid.UUID] = (),
) -> None:
    """Must be called inside an open transaction (values are transaction-local)."""
    await session.execute(
        text(
            "SELECT set_config('app.role', :role, true), set_config('app.user_id', :uid, true), "
            "set_config('app.school_id', :sid, true), "
            "set_config('app.student_school_ids', :ssids, true)"
        ),
        {
            "role": role,
            "uid": str(user_id) if user_id else "",
            "sid": str(school_id) if school_id else "",
            "ssids": ",".join(str(s) for s in student_school_ids),
        },
    )
