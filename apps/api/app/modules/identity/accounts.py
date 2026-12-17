"""Accounts created by someone else (super-admin, school admin, teacher): §24 temporary
password flow (DEC-034). The person receives a welcome e-mail and must choose a password."""

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security.passwords import generate_temporary_password, hash_password_async
from app.integrations.email import templates
from app.integrations.email.sender import send_safely
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.identity.service import revoke_all_sessions

TEMP_PASSWORD_TTL = timedelta(days=7)


async def email_taken(session: AsyncSession, email: str) -> bool:
    found = await session.execute(select(User.id).where(User.email == email))
    return found.scalar_one_or_none() is not None


async def _set_temporary_password(session: AsyncSession, user: User) -> str:
    temporary = generate_temporary_password()
    user.temp_password_hash = await hash_password_async(temporary)
    user.temp_password_expires_at = utcnow() + TEMP_PASSWORD_TTL
    return temporary


async def create_invited_account(
    session: AsyncSession,
    *,
    role: UserRole,
    school_id: uuid.UUID | None,
    school_name: str,
    email: str,
    first_name: str,
    last_name: str,
) -> User:
    if await email_taken(session, email):
        raise AppError(409, "already_exists", "Un compte existe déjà avec cette adresse e-mail.")
    user = User(
        id=uuid7(),
        role=role,
        school_id=school_id,
        email=email,
        status=UserStatus.PENDING_ACTIVATION,
        first_name=first_name,
        last_name=last_name,
    )
    temporary = await _set_temporary_password(session, user)
    session.add(user)
    await session.flush()
    await send_safely(
        templates.welcome_with_temporary_password(
            user.email, user.first_name, user.email, temporary, school_name
        )
    )
    return user


async def reissue_temporary_password(session: AsyncSession, user: User, school_name: str) -> None:
    """Only for accounts never activated: an active account uses « mot de passe oublié »."""
    if user.status != UserStatus.PENDING_ACTIVATION:
        raise AppError(
            409,
            "conflict",
            "Ce compte est déjà activé : la personne peut utiliser « Mot de passe oublié ».",
        )
    temporary = await _set_temporary_password(session, user)
    user.failed_login_count = 0
    user.locked_until = None
    await revoke_all_sessions(session, user.id)
    await send_safely(
        templates.welcome_with_temporary_password(
            user.email, user.first_name, user.email, temporary, school_name
        )
    )
