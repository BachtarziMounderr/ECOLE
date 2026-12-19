"""Account self-service (REQ-AUTH-011, REQ-PRIV-004, DEC-053): sign out the other devices, and
delete one's own learner account.

Deletion is immediate and irreversible: the identity is anonymised (e-mail, names, username,
birth date, guardian e-mail, password and MFA secrets), every session is revoked, the
conversations and everything else of Parcours 2 are purged with the notifications and push
subscriptions. Parcours 1 results stay attached to the anonymised identifier, so the schools
keep their historical statistics (DEC-008, DEC-053)."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.rls import set_rls_context
from app.core.security.passwords import verify_password_async
from app.modules.communication.models import Conversation, MessageFeedback
from app.modules.identity.models import MfaRecoveryCode, User, UserRole, UserStatus
from app.modules.identity.service import revoke_all_sessions, revoke_other_sessions
from app.modules.memory.models import LearnerErrorStat, LearningPath
from app.modules.notifications.models import (
    Notification,
    NotificationPreference,
    PushSubscription,
)


async def logout_others(session: AsyncSession, user_id: uuid.UUID, keep_family: uuid.UUID) -> None:
    await set_rls_context(session, role="system")
    await revoke_other_sessions(session, user_id, keep_family)
    await audit(session, "auth.logout_others", actor_id=user_id)


async def delete_account(session: AsyncSession, user_id: uuid.UUID, password: str) -> None:
    await set_rls_context(session, role="system")
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or user.role != UserRole.STUDENT or user.status == UserStatus.DELETED:
        raise AppError(404, "resource_not_found")
    if not await verify_password_async(user.password_hash, password):
        raise AppError(401, "invalid_credentials", "Mot de passe incorrect.")
    school_id = user.school_id
    # Parcours 2 and personal notices go entirely.
    await session.execute(delete(MessageFeedback).where(MessageFeedback.user_id == user_id))
    await session.execute(delete(Conversation).where(Conversation.user_id == user_id))
    await session.execute(
        delete(LearnerErrorStat).where(
            LearnerErrorStat.user_id == user_id,
            LearnerErrorStat.path == LearningPath.COMMUNICATION,
        )
    )
    for model in (Notification, PushSubscription, NotificationPreference, MfaRecoveryCode):
        await session.execute(delete(model).where(model.user_id == user_id))
    # The identity is anonymised; the row stays so that school results keep their owner id.
    user.email = f"deleted+{user.id}@invalid"
    user.username = None
    user.first_name = "Compte"
    user.last_name = "supprimé"
    user.birth_date = None
    user.guardian_email = None
    user.guardian_consent_at = None
    user.password_hash = None
    user.temp_password_hash = None
    user.temp_password_expires_at = None
    user.mfa_totp_secret_enc = None
    user.mfa_enabled_at = None
    user.status = UserStatus.DELETED
    user.deleted_at = utcnow()
    await revoke_all_sessions(session, user_id)
    await audit(session, "account.deleted", actor_id=user_id, school_id=school_id)
