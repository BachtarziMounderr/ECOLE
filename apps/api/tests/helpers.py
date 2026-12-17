"""HTTP-level helpers shared by integration tests."""

import re

import pyotp
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.email.sender import get_memory_outbox
from app.modules.identity.models import User, UserRole
from app.modules.schools.models import School
from tests.factories import DEFAULT_PASSWORD, make_user


async def login(client: AsyncClient, email: str, password: str = DEFAULT_PASSWORD) -> None:
    resp = await client.post("/api/v1/auth/login", json={"login": email, "password": password})
    assert resp.status_code == 200, resp.text


async def login_as(
    client: AsyncClient, db: AsyncSession, role: UserRole, school: School | None = None
) -> User:
    user = await make_user(db, role, school=school)
    if role == UserRole.SUPER_ADMIN:
        await login(client, user.email)
        setup = await client.post("/api/v1/auth/mfa/setup")
        assert setup.status_code == 200, setup.text
        code = pyotp.TOTP(setup.json()["secret"]).now()
        enabled = await client.post("/api/v1/auth/mfa/enable", json={"totp": code})
        assert enabled.status_code == 200, enabled.text
    else:
        await login(client, user.email)
    return user


def temporary_password_sent_to(email: str) -> str:
    """Extract the temporary password from the last welcome e-mail sent to `email`."""
    mails = [m for m in get_memory_outbox().outbox if m.to == email]
    assert mails, f"no e-mail sent to {email}"
    match = re.search(r"Mot de passe temporaire\s*:\s*(\S+)", mails[-1].text)
    assert match, mails[-1].text
    return match.group(1)
