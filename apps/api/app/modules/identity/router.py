"""/api/v1/auth and /api/v1/me endpoints."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select

from app.core.authz import (
    ACCESS_COOKIE,
    MFA_COOKIE,
    CurrentPrincipal,
    DbSession,
    Student,
)
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.middleware import CSRF_COOKIE
from app.core.rate_limit import hash_identifier, hit
from app.core.rls import set_rls_context
from app.core.security.tokens import TokenError, decode_access_token
from app.modules.identity import account, service
from app.modules.identity.models import User, UserRole
from app.modules.identity.schemas import (
    ChangePasswordIn,
    DeleteAccountIn,
    EmailIn,
    FirstLoginPasswordIn,
    LoginIn,
    LoginOut,
    MeOut,
    MePatchIn,
    MfaDisableIn,
    MfaEnableOut,
    MfaSetupOut,
    MfaVerifyIn,
    PendingVerificationOut,
    ResetPasswordIn,
    SignupIn,
    TokenIn,
    TotpIn,
)

REFRESH_COOKIE = "__Host-refresh"

auth_router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(prefix="/me", tags=["me"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _ip_hash(request: Request) -> str:
    return hash_identifier(_client_ip(request))


def _cookie(response: Response, name: str, value: str, max_age: int, *, http_only: bool) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        path="/",
        secure=get_settings().cookie_secure,
        httponly=http_only,
        samesite="strict",
    )


def _set_session_cookies(response: Response, issued: service.IssuedSession) -> None:
    settings = get_settings()
    _cookie(
        response,
        ACCESS_COOKIE,
        issued.access_token,
        settings.access_token_ttl_seconds,
        http_only=True,
    )
    _cookie(
        response,
        REFRESH_COOKIE,
        issued.refresh_token,
        settings.refresh_token_ttl_seconds,
        http_only=True,
    )
    _cookie(
        response,
        CSRF_COOKIE,
        secrets.token_urlsafe(24),
        settings.refresh_token_ttl_seconds,
        http_only=False,
    )
    response.delete_cookie(MFA_COOKIE, path="/", secure=get_settings().cookie_secure)


def _clear_cookies(response: Response) -> None:
    for name in (ACCESS_COOKIE, REFRESH_COOKIE, MFA_COOKIE):
        response.delete_cookie(name, path="/", secure=get_settings().cookie_secure, httponly=True)


async def _me(session: DbSession, user: User) -> MeOut:
    return await service.build_me(session, user)


@auth_router.post("/login", response_model=LoginOut)
async def login(
    body: LoginIn, request: Request, response: Response, session: DbSession
) -> LoginOut:
    await hit("login_ip", _client_ip(request), limit=100, window_seconds=900)
    await hit("login_account", body.login.lower(), limit=10, window_seconds=900)
    result = await service.login(
        session,
        body.login,
        body.password,
        user_agent=request.headers.get("user-agent"),
        ip_hash=_ip_hash(request),
    )
    if result.session is None:
        assert result.mfa_pending_token is not None
        _cookie(
            response,
            MFA_COOKIE,
            result.mfa_pending_token,
            get_settings().mfa_pending_ttl_seconds,
            http_only=True,
        )
        _cookie(response, CSRF_COOKIE, secrets.token_urlsafe(24), 3600, http_only=False)
        return LoginOut(
            user=None,
            must_change_password=False,
            mfa_required=True,
            mfa_setup_required=result.mfa_setup_required,
        )
    _set_session_cookies(response, result.session)
    return LoginOut(
        user=await _me(session, result.user),
        must_change_password=result.user.must_change_password,
        mfa_required=False,
    )


@auth_router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT)
async def refresh(request: Request, response: Response, session: DbSession) -> None:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AppError(401, "unauthenticated")
    _, issued = await service.rotate_refresh_token(
        session, token, user_agent=request.headers.get("user-agent"), ip_hash=_ip_hash(request)
    )
    _set_session_cookies(response, issued)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, session: DbSession) -> None:
    await service.logout(session, request.cookies.get(REFRESH_COOKIE))
    _clear_cookies(response)


@auth_router.post("/first-login/password", response_model=MeOut)
async def first_login_password(
    body: FirstLoginPasswordIn, principal: CurrentPrincipal, session: DbSession
) -> MeOut:
    user = await service.complete_first_login(
        session,
        principal.user_id,
        body.new_password,
        body.confirm.first_name,
        body.confirm.last_name,
        principal.session_family,
    )
    return await _me(session, user)


@auth_router.post(
    "/signup", status_code=status.HTTP_201_CREATED, response_model=PendingVerificationOut
)
async def signup(body: SignupIn, request: Request, session: DbSession) -> PendingVerificationOut:
    await hit("signup_ip", _client_ip(request), limit=30, window_seconds=3600)
    await service.signup_autonomous(session, body)
    return PendingVerificationOut()


@auth_router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
async def verify_email(body: TokenIn, request: Request, session: DbSession) -> None:
    await hit("verify_ip", _client_ip(request), limit=20, window_seconds=3600)
    await service.verify_email(session, body.token)


@auth_router.post("/verify-email/resend", status_code=status.HTTP_202_ACCEPTED)
async def resend_verification(body: EmailIn, request: Request, session: DbSession) -> None:
    await hit("resend_ip", _client_ip(request), limit=5, window_seconds=3600)
    await service.resend_email_verification(session, str(body.email))


@auth_router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(body: EmailIn, request: Request, session: DbSession) -> None:
    await hit("forgot_ip", _client_ip(request), limit=5, window_seconds=3600)
    await service.forgot_password(session, str(body.email))


@auth_router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(body: ResetPasswordIn, request: Request, session: DbSession) -> None:
    await hit("reset_ip", _client_ip(request), limit=10, window_seconds=3600)
    await service.reset_password(session, body.token, body.new_password)


@auth_router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: ChangePasswordIn, principal: CurrentPrincipal, session: DbSession
) -> None:
    # Bounds online guessing of the current password from a hijacked session.
    await hit("change_password", str(principal.user_id), limit=5, window_seconds=900)
    await service.change_password(
        session,
        principal.user_id,
        body.current_password,
        body.new_password,
        principal.session_family,
    )


@auth_router.post("/logout-others", status_code=status.HTTP_204_NO_CONTENT)
async def logout_others(principal: CurrentPrincipal, session: DbSession) -> None:
    """Signs out every other device; this one stays signed in (REQ-AUTH-011)."""
    await account.logout_others(session, principal.user_id, principal.session_family)


# --- MFA: reachable with a pending-MFA cookie (login step 2) or a full session ------------


async def _mfa_subject(request: Request, session: DbSession) -> tuple[User, bool]:
    """Return (user, is_pending). Pending = logged in with password, MFA not yet verified."""
    pending = request.cookies.get(MFA_COOKIE)
    token, is_pending = (pending, True) if pending else (request.cookies.get(ACCESS_COOKIE), False)
    if not token:
        raise AppError(401, "unauthenticated")
    try:
        claims = decode_access_token(token)
    except TokenError as exc:
        raise AppError(401, exc.code) from exc
    if claims.kind != ("mfa_pending" if is_pending else "access"):
        raise AppError(401, "unauthenticated")
    await set_rls_context(session, role="system")
    user = await session.get(User, claims.user_id)
    if user is None or user.role not in (UserRole.SUPER_ADMIN, UserRole.SCHOOL_ADMIN):
        raise AppError(403, "permission_denied")
    return user, is_pending


MfaSubject = Annotated[tuple[User, bool], Depends(_mfa_subject)]


@auth_router.post("/mfa/setup", response_model=MfaSetupOut)
async def mfa_setup(subject: MfaSubject, session: DbSession) -> MfaSetupOut:
    user, _ = subject
    uri, secret = await service.mfa_setup(session, user.id)
    return MfaSetupOut(otpauth_uri=uri, secret=secret)


@auth_router.post("/mfa/enable", response_model=MfaEnableOut)
async def mfa_enable(
    body: TotpIn, subject: MfaSubject, request: Request, response: Response, session: DbSession
) -> MfaEnableOut:
    user, is_pending = subject
    await hit("mfa", _client_ip(request), limit=10, window_seconds=900)
    await hit("mfa_user", str(user.id), limit=10, window_seconds=900)
    codes = await service.mfa_enable(session, user.id, body.totp)
    if is_pending:
        issued = await service.issue_session(
            session,
            user,
            mfa=True,
            user_agent=request.headers.get("user-agent"),
            ip_hash=_ip_hash(request),
        )
        _set_session_cookies(response, issued)
    return MfaEnableOut(recovery_codes=codes)


@auth_router.post("/mfa/verify", response_model=LoginOut)
async def mfa_verify(
    body: MfaVerifyIn,
    subject: MfaSubject,
    request: Request,
    response: Response,
    session: DbSession,
) -> LoginOut:
    user, is_pending = subject
    await hit("mfa", _client_ip(request), limit=10, window_seconds=900)
    await hit("mfa_user", str(user.id), limit=10, window_seconds=900)
    if not is_pending:
        raise AppError(409, "conflict", "Aucune vérification en attente.")
    user = await service.mfa_verify(session, user.id, body.totp, body.recovery_code)
    issued = await service.issue_session(
        session,
        user,
        mfa=True,
        user_agent=request.headers.get("user-agent"),
        ip_hash=_ip_hash(request),
    )
    _set_session_cookies(response, issued)
    return LoginOut(
        user=await _me(session, user),
        must_change_password=user.must_change_password,
        mfa_required=False,
    )


@auth_router.post("/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
async def mfa_disable(body: MfaDisableIn, principal: CurrentPrincipal, session: DbSession) -> None:
    await service.mfa_disable(session, principal.user_id, body.password, body.totp)


# --- /me ---------------------------------------------------------------------------------------


@me_router.get("", response_model=MeOut)
async def get_me(principal: CurrentPrincipal, session: DbSession) -> MeOut:
    user = await session.get(User, principal.user_id)
    if user is None:
        raise AppError(401, "unauthenticated")
    return await _me(session, user)


@me_router.patch("", response_model=MeOut)
async def patch_me(body: MePatchIn, principal: CurrentPrincipal, session: DbSession) -> MeOut:
    user = await session.get(User, principal.user_id)
    if user is None:
        raise AppError(401, "unauthenticated")
    changes = body.model_dump(exclude_unset=True)
    if "username" in changes and changes["username"] != user.username:
        taken = await session.execute(
            select(User.id).where(User.username == changes["username"], User.id != user.id)
        )
        if taken.scalar_one_or_none():
            raise AppError(409, "username_taken", "Cet identifiant est déjà utilisé.")
    for key, value in changes.items():
        setattr(user, key, value)
    return await _me(session, user)


@me_router.post("/delete-account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    body: DeleteAccountIn, response: Response, principal: Student, session: DbSession
) -> None:
    """A learner deletes their own account (REQ-PRIV-004, DEC-053); password required."""
    await hit("delete_account", str(principal.user_id), limit=5, window_seconds=900)
    await account.delete_account(session, principal.user_id, body.password)
    _clear_cookies(response)
