"""Privacy (REQ-PRIV-003, REQ-PRIV-006, DEC-081): the accepted policy version is stored at
signup, audit entries past their retention are purged by the only function allowed to."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.legal import PRIVACY_POLICY_VERSION
from app.core.rls import set_rls_context
from app.modules.identity.models import User
from app.modules.platform.jobs import months_before, purge_audit
from tests.integration.test_auth import SIGNUP


async def test_signup_stores_the_accepted_policy_version(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    assert (await client.post("/api/v1/auth/signup", json=SIGNUP)).status_code == 201
    user = await owner_db.scalar(select(User).where(User.email == SIGNUP["email"]))
    assert user is not None
    assert user.terms_version == PRIVACY_POLICY_VERSION and user.terms_accepted_at is not None


async def test_audit_entries_past_retention_are_purged(
    owner_db: AsyncSession, app_engine: Any
) -> None:
    await set_rls_context(owner_db, role="system")
    await audit(owner_db, "test.old")
    await audit(owner_db, "test.recent")
    await owner_db.flush()
    await owner_db.execute(
        text(
            "UPDATE audit_logs SET created_at = now() - interval '13 months' "
            "WHERE action = 'test.old'"
        )
    )
    await owner_db.commit()
    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(session, role="system")
        assert await purge_audit(session, datetime.now(UTC)) >= 1
        # The app role itself still cannot delete audit entries, nor purge recent ones.
        with pytest.raises(DBAPIError):
            async with session.begin_nested():
                await session.execute(
                    text("SELECT purge_audit_logs(:b)"),
                    {"b": datetime.now(UTC) - timedelta(days=1)},
                )
    actions = set((await owner_db.scalars(text("SELECT action FROM audit_logs"))).all())
    assert "test.recent" in actions and "test.old" not in actions


def test_months_before_clamps_to_the_end_of_the_month() -> None:
    assert months_before(datetime(2027, 3, 31, tzinfo=UTC), 1) == datetime(2027, 2, 28, tzinfo=UTC)
    assert months_before(datetime(2028, 3, 31, tzinfo=UTC), 1) == datetime(2028, 2, 29, tzinfo=UTC)
    assert months_before(datetime(2027, 1, 15, tzinfo=UTC), 12) == datetime(2026, 1, 15, tzinfo=UTC)
