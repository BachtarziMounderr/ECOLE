"""The request transaction commits BEFORE the response is sent (FastAPI scope="function").

Otherwise a client could get 200 for a write that later fails to commit, or race its own next
request against the commit (seen in E2E: login, then /me before the session row exists)."""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import create_app
from app.modules.identity.models import UserRole
from tests.helpers import login_as
from tests.integration.conftest import _add_csrf


async def test_commit_failure_is_reported_to_the_client(
    owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A client that sees exactly what is sent on the wire (no re-raised app exceptions).
    transport = ASGITransport(app=create_app(), raise_app_exceptions=False)
    client = AsyncClient(transport=transport, base_url="https://testserver")
    client.event_hooks["request"] = [_add_csrf(client)]
    await login_as(client, owner_db, UserRole.STUDENT)
    original = AsyncSession.commit

    async def failing(self: AsyncSession) -> None:
        if self is not owner_db:
            raise RuntimeError("simulated commit failure")
        await original(self)

    monkeypatch.setattr(AsyncSession, "commit", failing)
    resp = await client.patch("/api/v1/me", json={"first_name": "Lina"})
    await client.aclose()
    assert resp.status_code == 500  # with scope="request" the client would have received 200
    assert resp.json()["code"] == "internal_error"
