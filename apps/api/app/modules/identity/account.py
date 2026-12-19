"""Account self-service (REQ-AUTH-011, REQ-PRIV-004, DEC-053): sign out the other devices, and
delete one's own learner account.

Deletion is immediate and irreversible: the identity is anonymised (e-mail, names, username,
birth date, guardian e-mail, password and MFA secrets), every session is revoked, the
conversations and everything else of Parcours 2 are purged with the notifications and push
subscriptions. Parcours 1 results stay attached to the anonymised identifier, so the schools
keep their historical statistics (DEC-008, DEC-053)."""

import uuid

from sqlalchemy import delete, exists, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.rls import set_rls_context
from app.core.security.passwords import verify_password_async
from app.modules.communication.models import Conversation, MessageFeedback
from app.modules.content.models import Notion
from app.modules.identity.models import MfaRecoveryCode, OneTimeToken, User, UserRole, UserStatus
from app.modules.identity.service import revoke_all_sessions, revoke_other_sessions
from app.modules.memory.models import LearnerErrorStat, LearnerNotion, LearningPath, NotionSource
from app.modules.notifications.models import (
    Notification,
    NotificationPreference,
    PushSubscription,
)
from app.modules.organization.models import SchoolMembership
from app.modules.school.models import CsvImport

# Every table holding a learner's rows (FK to users), classified; a test keeps this complete.
# Purged: Parcours 2, personal notices, secrets and the memory met only in conversations.
PURGED_TABLES = frozenset(
    {
        "conversations",
        "conversation_messages",  # cascade from conversations
        "message_feedback",
        "learner_error_stats",  # communication rows only
        "notion_sources",  # communication rows only
        "learner_notions",  # notions met only in conversations (cascade: reviews, lapses)
        "review_events",
        "notion_lapses",
        "notions",  # personal notions left without any learner notion
        "notifications",
        "notification_preferences",
        "push_subscriptions",
        "mfa_recovery_codes",
        "one_time_tokens",
    }
)
# Kept under the anonymised id: Parcours 1 results and school history (DEC-008, DEC-053).
KEPT_TABLES = frozenset(
    {
        "school_memberships",
        "class_enrollments",
        "group_members",
        "invitation_code_uses",
        "learner_languages",
        "lesson_progress",
        "exercise_attempts",
        "assessment_attempts",
        "ai_practice_items",
        "placement_sessions",
        "level_proposals",
        "level_changes",
        "ai_usage",  # cost accounting, no content
        "refresh_tokens",  # all revoked: token hashes only, they expire
        "courses",  # owned by staff, never by a learner
        "documents",  # idem
    }
)


async def _purge_communication_memory(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Notions met in conversations: the sources go, and a notion met nowhere else goes with
    its reviews; one also met in a lesson stays (Parcours 1)."""
    met = list(
        (
            await session.scalars(
                select(NotionSource.learner_notion_id).where(
                    NotionSource.user_id == user_id,
                    NotionSource.path == LearningPath.COMMUNICATION,
                )
            )
        ).all()
    )
    await session.execute(
        delete(NotionSource).where(
            NotionSource.user_id == user_id, NotionSource.path == LearningPath.COMMUNICATION
        )
    )
    if met:
        await session.execute(
            delete(LearnerNotion).where(
                LearnerNotion.user_id == user_id,
                LearnerNotion.id.in_(met),
                ~exists().where(NotionSource.learner_notion_id == LearnerNotion.id),
            )
        )
    await session.execute(
        delete(Notion).where(
            Notion.owner_id == user_id,
            ~exists().where(LearnerNotion.notion_id == Notion.id),
        )
    )


async def _scrub_school_records(session: AsyncSession, user: User) -> None:
    """Identity copies outside the user row: the student number of the memberships and the
    learner's lines in the parsed CSV imports of their schools (no FK, so not in the table
    classification test)."""
    await session.execute(
        update(SchoolMembership)
        .where(SchoolMembership.user_id == user.id)
        .values(student_number=None)
    )
    email = user.email.lower()
    schools = select(SchoolMembership.school_id).where(SchoolMembership.user_id == user.id)
    for imported in (
        await session.scalars(select(CsvImport).where(CsvImport.school_id.in_(schools)))
    ).all():
        rows = list(imported.rows or [])
        changed = False
        for index, row in enumerate(rows):
            data = row.get("data") or {}
            if email in {str(row.get("email") or "").lower(), str(data.get("email", "")).lower()}:
                rows[index] = {**row, "data": {}, "email": None}
                changed = True
        if changed:
            imported.rows = rows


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
    # Waits for a conversation being started (same key as communication.start, which holds it
    # through the AI call): nothing of Parcours 2 can be written after this purge.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"conversation:{user_id}"},
    )
    await _scrub_school_records(session, user)
    # Parcours 2 and personal notices go entirely.
    await session.execute(delete(MessageFeedback).where(MessageFeedback.user_id == user_id))
    await session.execute(delete(Conversation).where(Conversation.user_id == user_id))
    await session.execute(
        delete(LearnerErrorStat).where(
            LearnerErrorStat.user_id == user_id,
            LearnerErrorStat.path == LearningPath.COMMUNICATION,
        )
    )
    await _purge_communication_memory(session, user_id)
    for model in (
        Notification,
        PushSubscription,
        NotificationPreference,
        MfaRecoveryCode,
        OneTimeToken,
    ):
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
