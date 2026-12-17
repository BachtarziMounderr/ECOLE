"""JWT access tokens and opaque random tokens (only their SHA-256 hash is stored)."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

import jwt

from app.core.config import get_settings

ALGORITHM = "HS256"
TokenKind = Literal["access", "mfa_pending"]


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    role: str
    school_id: uuid.UUID | None
    session_family: uuid.UUID
    mfa: bool
    kind: TokenKind


def encode_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    school_id: uuid.UUID | None,
    session_family: uuid.UUID,
    mfa: bool,
    now: datetime,
    kind: TokenKind = "access",
) -> str:
    settings = get_settings()
    ttl = (
        settings.access_token_ttl_seconds if kind == "access" else settings.mfa_pending_ttl_seconds
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "sch": str(school_id) if school_id else None,
        "fam": str(session_family),
        "mfa": mfa,
        "knd": kind,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


class TokenError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def decode_access_token(token: str) -> AccessClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp", "iat", "role", "fam", "knd"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("token_expired") from exc
    except jwt.PyJWTError as exc:
        raise TokenError("unauthenticated") from exc
    return AccessClaims(
        user_id=uuid.UUID(payload["sub"]),
        role=str(payload["role"]),
        school_id=uuid.UUID(payload["sch"]) if payload.get("sch") else None,
        session_family=uuid.UUID(payload["fam"]),
        mfa=bool(payload.get("mfa", False)),
        kind=payload["knd"],
    )


def new_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
