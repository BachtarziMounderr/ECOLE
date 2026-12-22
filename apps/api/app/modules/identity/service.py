"""Authentication business logic (DEC-033, DEC-034, DEC-040, DEC-055).

Auth flows run under the explicit 'system' RLS context: they must look users up before any
principal exists. Every branch keeps responses uniform to avoid user enumeration."""

import secrets
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pyotp
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.legal import PRIVACY_POLICY_VERSION
from app.core.rls import set_rls_context
from app.core.security import crypto
from app.core.security.passwords import (
    hash_password_async,
    needs_rehash,
    password_policy_errors,
    verify_password_async,
)
from app.core.security.tokens import encode_access_token, hash_token, new_opaque_token
from app.integrations.email import templates
from app.integrations.email.sender import send_safely
from app.modules.identity.models import (
    MfaRecoveryCode,
    OneTimeToken,
    OneTimeTokenPurpose,
    RefreshToken,
    User,
    UserRole,
    UserStatus,
)
from app.modules.identity.schemas import MembershipRef, MeOut, SchoolRef, SignupIn
from app.modules.organization.models import (
    MembershipStatus,
    SchoolMembership,
    TeacherPermissionGrant,
)
from app.modules.schools.appearance import appearance_of
from app.modules.schools.models import School, SchoolStatus

LOCK_AFTER_FAILURES = 5
LOCK_MINUTES = 15
LOCK_MAX_MINUTES = 60  # bounded: a lock is also a denial-of-service lever (DEC-058)
EMAIL_VERIFICATION_TTL = timedelta(hours=24)
PASSWORD_RESET_TTL = timedelta(minutes=30)
REFRESH_REUSE_GRACE = timedelta(seconds=30)
LEGAL_MAJORITY_AGE = 19  # Algerian civil majority — to be confirmed by counsel (DEC-040)
TOTP_ISSUER = "Lingua AI"
RECOVERY_CODE_COUNT = 10


@dataclass(frozen=True)
class IssuedSession:
    access_token: str
    refresh_token: str
    family_id: uuid.UUID
    refresh_id: uuid.UUID


@dataclass(frozen=True)
class LoginResult:
    user: User
    session: IssuedSession | None  # None when MFA is pending
    mfa_pending_token: str | None
    mfa_setup_required: bool


def _weak_password(password: str, user: User | None = None, email: str = "") -> None:
    inputs: tuple[str, ...] = (email.split("@")[0],) if email else ()
    if user is not None:
        inputs = (*inputs, user.first_name, user.last_name, user.username or "")
    errors = password_policy_errors(password, user_inputs=inputs)
    if errors:
        raise AppError(
            422,
            "weak_password",
            "Le mot de passe ne respecte pas les règles de sécurité.",
            errors=[{"field": "password", "code": e, "message": e} for e in errors],
        )


async def _system(session: AsyncSession) -> None:
    await set_rls_context(session, role="system")


async def find_user_by_login(session: AsyncSession, login: str) -> User | None:
    login = login.strip()
    column = User.email if "@" in login else User.username
    result = await session.execute(select(User).where(column == login))
    return result.scalar_one_or_none()


async def issue_session(
    session: AsyncSession,
    user: User,
    *,
    mfa: bool,
    user_agent: str | None,
    ip_hash: str | None,
    family_id: uuid.UUID | None = None,
) -> IssuedSession:
    now = utcnow()
    family = family_id or uuid7()
    refresh = new_opaque_token()
    refresh_id = uuid7()
    session.add(
        RefreshToken(
            id=refresh_id,
            user_id=user.id,
            family_id=family,
            token_hash=hash_token(refresh),
            mfa=mfa,
            expires_at=now + timedelta(seconds=get_settings().refresh_token_ttl_seconds),
            user_agent=(user_agent or "")[:300] or None,
            ip_hash=ip_hash,
            created_at=now,
        )
    )
    access = encode_access_token(
        user_id=user.id,
        role=user.role.value,
        school_id=user.school_id,
        session_family=family,
        mfa=mfa,
        now=now,
    )
    return IssuedSession(
        access_token=access, refresh_token=refresh, family_id=family, refresh_id=refresh_id
    )


async def login(
    session: AsyncSession,
    login_value: str,
    password: str,
    *,
    user_agent: str | None,
    ip_hash: str | None,
) -> LoginResult:
    await _system(session)
    now = utcnow()
    user = await find_user_by_login(session, login_value)
    if user is None or user.status == UserStatus.DELETED:
        await verify_password_async(None, password)  # constant-ish time
        raise _invalid_credentials()
    if user.locked_until is not None and user.locked_until > now:
        # During a lock every answer is the generic 401, right password or not: no password
        # oracle and no account enumeration. Same Argon2 work as a normal attempt.
        await verify_password_async(user.password_hash, password)
        raise _invalid_credentials()

    temp_login = False
    if await verify_password_async(user.password_hash, password):
        if user.password_hash and needs_rehash(user.password_hash):
            user.password_hash = await hash_password_async(password)
    elif user.temp_password_hash and await verify_password_async(user.temp_password_hash, password):
        if not user.temp_password_expires_at or user.temp_password_expires_at <= now:
            raise AppError(
                401,
                "temp_password_expired",
                "Ce mot de passe temporaire a expiré. Demandez-en un nouveau à votre école.",
            )
        temp_login = True
    else:
        await _register_failure(session, user, now, ip_hash)
        await session.commit()  # persist the failure counter before raising
        raise _invalid_credentials()

    if user.status == UserStatus.SUSPENDED:
        raise AppError(403, "account_suspended", "Ce compte est suspendu.")
    if (
        user.status == UserStatus.PENDING_ACTIVATION
        and not temp_login
        and user.email_verified_at is None
    ):
        raise AppError(
            403, "email_not_verified", "Confirmez votre adresse e-mail pour vous connecter."
        )
    if user.school_id is not None:
        school = await session.get(School, user.school_id)
        if school is None or school.status != SchoolStatus.ACTIVE:
            raise AppError(403, "school_suspended", "L'accès de votre établissement est suspendu.")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if temp_login:
        user.must_change_password = True

    needs_mfa = user.role == UserRole.SUPER_ADMIN or (
        user.role == UserRole.SCHOOL_ADMIN and user.mfa_enabled_at is not None
    )
    if needs_mfa:  # also for temporary-password logins: MFA is never skipped
        pending = encode_access_token(
            user_id=user.id,
            role=user.role.value,
            school_id=user.school_id,
            session_family=uuid7(),
            mfa=False,
            now=now,
            kind="mfa_pending",
        )
        await audit(session, "auth.login_mfa_pending", actor_id=user.id, ip_hash=ip_hash)
        return LoginResult(user, None, pending, user.mfa_enabled_at is None)

    issued = await issue_session(session, user, mfa=False, user_agent=user_agent, ip_hash=ip_hash)
    await audit(
        session,
        "auth.login",
        actor_id=user.id,
        actor_role=user.role.value,
        school_id=user.school_id,
        ip_hash=ip_hash,
        metadata={"temporary_password": temp_login},
    )
    return LoginResult(user, issued, None, False)


def _invalid_credentials() -> AppError:
    return AppError(
        401,
        "invalid_credentials",
        "Identifiant ou mot de passe incorrect. Après plusieurs échecs, le compte est "
        "temporairement bloqué : utilisez « Mot de passe oublié » si besoin.",
    )


async def _register_failure(
    session: AsyncSession, user: User, now: datetime, ip_hash: str | None
) -> None:
    user.failed_login_count += 1
    if user.failed_login_count % LOCK_AFTER_FAILURES == 0:
        # Each new batch of 5 failures locks again, twice as long (15 min, 30 min, then 1 h max).
        # The counter only resets on a successful login or a password reset, which is also
        # the owner's way out of a lock (forgot-password e-mail).
        rounds = user.failed_login_count // LOCK_AFTER_FAILURES
        minutes = min(LOCK_MINUTES * 2 ** (rounds - 1), LOCK_MAX_MINUTES)
        user.locked_until = now + timedelta(minutes=minutes)
    await audit(
        session,
        "auth.login_failed",
        actor_id=user.id,
        school_id=user.school_id,
        ip_hash=ip_hash,
        metadata={"failures": user.failed_login_count},
    )


async def rotate_refresh_token(
    session: AsyncSession, refresh_token: str, *, user_agent: str | None, ip_hash: str | None
) -> tuple[User, IssuedSession]:
    await _system(session)
    now = utcnow()
    token = (
        await session.execute(
            select(RefreshToken)
            .where(RefreshToken.token_hash == hash_token(refresh_token))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if token is None:
        raise AppError(401, "unauthenticated")
    if token.revoked_at is not None:
        if token.replaced_by_id and now - token.revoked_at < REFRESH_REUSE_GRACE:
            # Concurrent refresh from another tab: the sibling response already set new cookies.
            raise AppError(401, "token_rotated")
        await revoke_family(session, token.family_id, now)
        await audit(
            session,
            "auth.refresh_reuse_detected",
            actor_id=token.user_id,
            ip_hash=ip_hash,
            metadata={"family": str(token.family_id)},
        )
        await session.commit()
        raise AppError(401, "reuse_detected")
    if token.expires_at <= now:
        raise AppError(401, "token_expired")
    user = await session.get(User, token.user_id)
    if user is None or user.status in (UserStatus.SUSPENDED, UserStatus.DELETED):
        await revoke_family(session, token.family_id, now)
        await session.commit()
        raise AppError(401, "unauthenticated")
    issued = await issue_session(
        session,
        user,
        mfa=token.mfa,
        user_agent=user_agent,
        ip_hash=ip_hash,
        family_id=token.family_id,
    )
    await session.flush()  # the replacement row must exist before it is referenced
    token.revoked_at = now
    token.replaced_by_id = issued.refresh_id
    return user, issued


async def revoke_family(session: AsyncSession, family_id: uuid.UUID, now: datetime) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def revoke_all_sessions(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def revoke_other_sessions(
    session: AsyncSession, user_id: uuid.UUID, keep_family: uuid.UUID
) -> None:
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.family_id != keep_family,
        )
        .values(revoked_at=utcnow())
    )


async def logout(session: AsyncSession, refresh_token: str | None) -> None:
    if not refresh_token:
        return
    await _system(session)
    token = (
        await session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token))
        )
    ).scalar_one_or_none()
    if token is not None:
        await revoke_family(session, token.family_id, utcnow())
        await audit(session, "auth.logout", actor_id=token.user_id)


async def complete_first_login(
    session: AsyncSession,
    user_id: uuid.UUID,
    new_password: str,
    first_name: str,
    last_name: str,
    keep_family: uuid.UUID,
) -> User:
    """§24: the student replaces the temporary password and confirms their information."""
    await _system(session)
    user = await session.get(User, user_id)
    if user is None or not user.must_change_password:
        raise AppError(409, "conflict", "Aucun changement de mot de passe n'est attendu.")
    user.first_name, user.last_name = first_name, last_name
    _weak_password(new_password, user, user.email)
    if user.temp_password_hash and await verify_password_async(
        user.temp_password_hash, new_password
    ):
        raise AppError(422, "weak_password", "Choisissez un mot de passe différent du temporaire.")
    now = utcnow()
    user.password_hash = await hash_password_async(new_password)
    user.temp_password_hash = None
    user.temp_password_expires_at = None
    user.must_change_password = False
    user.status = UserStatus.ACTIVE
    user.email_verified_at = user.email_verified_at or now  # the welcome e-mail proved it
    # Any other session opened with the (possibly leaked) temporary password dies here.
    await revoke_other_sessions(session, user.id, keep_family)
    await audit(
        session,
        "auth.first_login_completed",
        actor_id=user.id,
        actor_role=user.role.value,
        school_id=user.school_id,
    )
    return user


def _age_on(birth: date, today: date) -> int:
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


async def register_student(session: AsyncSession, data: SignupIn) -> User | None:
    """Validate and create a self-registered learner (pending e-mail verification).

    Returns None when the e-mail already has an account: the caller answers exactly as on
    success (anti-enumeration) and e-mails the owner instead. Same Argon2 cost (timing).
    Runs in the 'system' RLS context: the caller has authorized the operation."""
    await _system(session)
    now = utcnow()
    age = _age_on(data.birth_date, now.date())
    if age < 0 or age > 120:
        raise AppError(422, "validation_error", "Date de naissance invalide.")
    if age < LEGAL_MAJORITY_AGE and not data.guardian_consent:
        raise AppError(
            422,
            "guardian_consent_required",
            "L'accord d'un représentant légal est requis pour les mineurs.",
        )
    if data.username:
        taken = await session.execute(select(User.id).where(User.username == data.username))
        if taken.scalar_one_or_none():
            raise AppError(409, "username_taken", "Cet identifiant est déjà utilisé.")
    _weak_password(data.password, email=str(data.email))
    existing = await find_user_by_login(session, str(data.email))
    if existing is not None:
        await hash_password_async(data.password)
        return None
    user = User(
        id=uuid7(),
        role=UserRole.STUDENT,
        email=str(data.email),
        username=data.username,
        password_hash=await hash_password_async(data.password),
        status=UserStatus.PENDING_ACTIVATION,
        first_name=data.first_name,
        last_name=data.last_name,
        birth_date=data.birth_date,
        guardian_consent_at=now if age < LEGAL_MAJORITY_AGE else None,
        guardian_email=str(data.guardian_email) if data.guardian_email else None,
        terms_version=PRIVACY_POLICY_VERSION,
        terms_accepted_at=now,
    )
    session.add(user)
    await session.flush()
    return user


async def signup_autonomous(session: AsyncSession, data: SignupIn) -> None:
    """§26 autonomous signup. Uniform response whether the e-mail exists (anti-enumeration)."""
    user = await register_student(session, data)
    if user is None:
        # Do not reveal the account exists; the owner gets a password-reset hint instead.
        existing = await find_user_by_login(session, str(data.email))
        if existing is not None:
            await create_and_send_password_reset(session, existing)
        return
    await audit(session, "auth.signup", actor_id=user.id, actor_role="student")
    await create_and_send_email_verification(session, user)


async def _create_one_time_token(
    session: AsyncSession, user: User, purpose: OneTimeTokenPurpose, ttl: timedelta
) -> str:
    now = utcnow()
    # A new token invalidates the previous unused ones of the same purpose.
    await session.execute(
        update(OneTimeToken)
        .where(
            OneTimeToken.user_id == user.id,
            OneTimeToken.purpose == purpose,
            OneTimeToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw = new_opaque_token()
    session.add(
        OneTimeToken(
            id=uuid7(),
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=now + ttl,
            created_at=now,
        )
    )
    return raw


async def create_and_send_email_verification(session: AsyncSession, user: User) -> None:
    raw = await _create_one_time_token(
        session, user, OneTimeTokenPurpose.EMAIL_VERIFICATION, EMAIL_VERIFICATION_TTL
    )
    await send_safely(templates.email_verification(user.email, user.first_name, raw))


async def create_and_send_password_reset(session: AsyncSession, user: User) -> None:
    raw = await _create_one_time_token(
        session, user, OneTimeTokenPurpose.PASSWORD_RESET, PASSWORD_RESET_TTL
    )
    await send_safely(templates.password_reset(user.email, user.first_name, raw))


async def _consume_token(session: AsyncSession, raw: str, purpose: OneTimeTokenPurpose) -> User:
    now = utcnow()
    token = (
        await session.execute(
            select(OneTimeToken).where(
                OneTimeToken.token_hash == hash_token(raw), OneTimeToken.purpose == purpose
            )
        )
    ).scalar_one_or_none()
    if token is None or token.used_at is not None or token.expires_at <= now:
        raise AppError(410, "token_invalid", "Ce lien n'est plus valide.")
    token.used_at = now
    user = await session.get(User, token.user_id)
    if user is None or user.status in (UserStatus.DELETED, UserStatus.SUSPENDED):
        raise AppError(410, "token_invalid", "Ce lien n'est plus valide.")
    return user


async def verify_email(session: AsyncSession, raw: str) -> None:
    await _system(session)
    user = await _consume_token(session, raw, OneTimeTokenPurpose.EMAIL_VERIFICATION)
    user.email_verified_at = utcnow()
    if user.status == UserStatus.PENDING_ACTIVATION and not user.must_change_password:
        user.status = UserStatus.ACTIVE
    await audit(session, "auth.email_verified", actor_id=user.id)


async def resend_email_verification(session: AsyncSession, email: str) -> None:
    await _system(session)
    user = await find_user_by_login(session, email)
    if user is not None and user.email_verified_at is None and user.status != UserStatus.DELETED:
        await create_and_send_email_verification(session, user)


async def forgot_password(session: AsyncSession, email: str) -> None:
    await _system(session)
    user = await find_user_by_login(session, email)
    if user is not None and user.status in (UserStatus.ACTIVE, UserStatus.PENDING_ACTIVATION):
        await create_and_send_password_reset(session, user)
        await audit(session, "auth.password_reset_requested", actor_id=user.id)


async def reset_password(session: AsyncSession, raw: str, new_password: str) -> None:
    await _system(session)
    user = await _consume_token(session, raw, OneTimeTokenPurpose.PASSWORD_RESET)
    _weak_password(new_password, user, user.email)
    user.password_hash = await hash_password_async(new_password)
    user.temp_password_hash = None
    user.temp_password_expires_at = None
    user.must_change_password = False
    user.failed_login_count = 0
    user.locked_until = None
    user.email_verified_at = user.email_verified_at or utcnow()  # link received by e-mail
    if user.status == UserStatus.PENDING_ACTIVATION:
        user.status = UserStatus.ACTIVE
    await revoke_all_sessions(session, user.id)
    await audit(session, "auth.password_reset", actor_id=user.id, school_id=user.school_id)


async def change_password(
    session: AsyncSession, user_id: uuid.UUID, current: str, new: str, keep_family: uuid.UUID
) -> None:
    await _system(session)
    user = await session.get(User, user_id)
    if user is None or not await verify_password_async(user.password_hash, current):
        raise AppError(401, "invalid_credentials", "Mot de passe actuel incorrect.")
    _weak_password(new, user, user.email)
    user.password_hash = await hash_password_async(new)
    await revoke_other_sessions(session, user.id, keep_family)
    await audit(session, "auth.password_changed", actor_id=user.id, school_id=user.school_id)


# --- MFA (TOTP) -----------------------------------------------------------------------------


async def mfa_setup(session: AsyncSession, user_id: uuid.UUID) -> tuple[str, str]:
    await _system(session)
    # Row lock: concurrent verifications of one code are serialised (anti-replay).
    user = await session.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None or user.role not in (UserRole.SUPER_ADMIN, UserRole.SCHOOL_ADMIN):
        raise AppError(403, "permission_denied")
    if user.mfa_enabled_at is not None:
        raise AppError(409, "conflict", "La double authentification est déjà activée.")
    secret = pyotp.random_base32()
    user.mfa_totp_secret_enc = crypto.encrypt(secret)
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=TOTP_ISSUER)
    return uri, secret


MFA_MAX_FAILURES = 5
MFA_LOCK_MINUTES = 15
LOCK_MAX_MINUTES = 60  # bounded: a lock is also a denial-of-service lever (DEC-058)


def _totp_ok(user: User, code: str) -> bool:
    """Accept the current step ±1, never a step already used (anti-replay)."""
    if not user.mfa_totp_secret_enc:
        return False
    totp = pyotp.TOTP(crypto.decrypt(user.mfa_totp_secret_enc))
    now = utcnow()
    current = totp.timecode(now)
    for step in (current - 1, current, current + 1):
        if user.mfa_last_used_step is not None and step <= user.mfa_last_used_step:
            continue
        if secrets.compare_digest(totp.generate_otp(step), code):
            user.mfa_last_used_step = step
            return True
    return False


async def _mfa_failure(session: AsyncSession, user: User) -> AppError:
    """Count MFA failures toward the account lock (shared with password lockout)."""
    user.mfa_failed_count += 1
    if user.mfa_failed_count >= MFA_MAX_FAILURES:
        user.locked_until = utcnow() + timedelta(minutes=MFA_LOCK_MINUTES)
        user.mfa_failed_count = 0
    await audit(session, "auth.mfa_failed", actor_id=user.id, school_id=user.school_id)
    await session.commit()
    return AppError(401, "invalid_totp", "Code de vérification invalide.")


async def mfa_enable(session: AsyncSession, user_id: uuid.UUID, code: str) -> list[str]:
    await _system(session)
    # Row lock: concurrent verifications of one code are serialised (anti-replay).
    user = await session.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None or user.mfa_enabled_at is not None:
        raise AppError(422, "invalid_totp", "Code de vérification invalide.")
    if not _totp_ok(user, code):
        raise await _mfa_failure(session, user)
    now = utcnow()
    user.mfa_enabled_at = now
    codes = [new_opaque_token(8)[:10] for _ in range(RECOVERY_CODE_COUNT)]
    for raw in codes:
        session.add(
            MfaRecoveryCode(id=uuid7(), user_id=user.id, code_hash=hash_token(raw), created_at=now)
        )
    await audit(session, "auth.mfa_enabled", actor_id=user.id, school_id=user.school_id)
    return codes


async def mfa_verify(
    session: AsyncSession, user_id: uuid.UUID, totp: str | None, recovery_code: str | None
) -> User:
    await _system(session)
    # Row lock: concurrent verifications of one code are serialised (anti-replay).
    user = await session.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None or user.mfa_enabled_at is None:
        raise AppError(401, "unauthenticated")
    if user.locked_until and user.locked_until > utcnow():
        raise AppError(423, "account_locked", "Compte temporairement verrouillé.")
    if totp and _totp_ok(user, totp):
        user.mfa_failed_count = 0
        return user
    if recovery_code:
        row = (
            await session.execute(
                select(MfaRecoveryCode).where(
                    MfaRecoveryCode.user_id == user.id,
                    MfaRecoveryCode.code_hash == hash_token(recovery_code),
                    MfaRecoveryCode.used_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if row is not None:
            row.used_at = utcnow()
            user.mfa_failed_count = 0
            await audit(session, "auth.mfa_recovery_code_used", actor_id=user.id)
            return user
    raise await _mfa_failure(session, user)


async def mfa_disable(session: AsyncSession, user_id: uuid.UUID, password: str, code: str) -> None:
    await _system(session)
    # Row lock: concurrent verifications of one code are serialised (anti-replay).
    user = await session.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None or user.role != UserRole.SCHOOL_ADMIN:
        raise AppError(403, "permission_denied", "La double authentification est obligatoire.")
    if not await verify_password_async(user.password_hash, password) or not _totp_ok(user, code):
        raise AppError(401, "invalid_credentials")
    user.mfa_enabled_at = None
    user.mfa_totp_secret_enc = None
    await session.execute(
        update(MfaRecoveryCode)
        .where(MfaRecoveryCode.user_id == user.id, MfaRecoveryCode.used_at.is_(None))
        .values(used_at=utcnow())
    )
    await audit(session, "auth.mfa_disabled", actor_id=user.id, school_id=user.school_id)


# --- /me ---------------------------------------------------------------------------------------


def collation_key(text: str) -> str:
    """French-friendly ordering independent of the database collation (É sorts with E)."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


async def build_me(session: AsyncSession, user: User) -> MeOut:
    """Always read from the database (login, MFA and /me answer the same thing)."""
    permissions: list[str] = []
    if user.role == UserRole.TEACHER:
        grants = await session.execute(
            select(TeacherPermissionGrant.permission).where(
                TeacherPermissionGrant.teacher_id == user.id
            )
        )
        permissions = [str(p) for p in grants.scalars().all()]
    school_ref = None
    if user.school_id is not None:
        school = await session.get(School, user.school_id)
        if school is not None:
            school_ref = SchoolRef(
                id=school.id, name=school.name, appearance=appearance_of(school.settings)
            )
    memberships: list[MembershipRef] = []
    if user.role == UserRole.STUDENT:
        rows = await session.execute(
            select(School.id, School.name, School.settings)
            .join(SchoolMembership, SchoolMembership.school_id == School.id)
            .where(
                SchoolMembership.user_id == user.id,
                SchoolMembership.status == MembershipStatus.ACTIVE,
                School.status == SchoolStatus.ACTIVE,
            )
        )
        memberships = sorted(
            (
                MembershipRef(
                    school_id=r.id, school_name=r.name, appearance=appearance_of(r.settings)
                )
                for r in rows
            ),
            key=lambda m: collation_key(m.school_name),
        )
    return MeOut(
        id=user.id,
        role=user.role.value,
        email=user.email,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        school=school_ref,
        memberships=memberships,
        ui_locale=user.ui_locale,
        timezone=user.timezone,
        must_change_password=user.must_change_password,
        mfa_enabled=user.mfa_enabled_at is not None,
        permissions=sorted(permissions),
    )
