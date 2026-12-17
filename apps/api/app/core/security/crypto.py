"""Symmetric encryption for secrets stored in DB (TOTP seeds)."""

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet

from app.core.config import get_settings


@lru_cache
def _fernet() -> Fernet:
    settings = get_settings()
    key = settings.field_encryption_key.get_secret_value()
    if not key or key.startswith("change-me"):
        if settings.is_production:
            raise RuntimeError("FIELD_ENCRYPTION_KEY must be set in production")
        digest = hashlib.sha256(settings.jwt_secret.get_secret_value().encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key.encode())


def encrypt(value: str) -> bytes:
    return _fernet().encrypt(value.encode("utf-8"))


def decrypt(token: bytes) -> str:
    return _fernet().decrypt(token).decode("utf-8")
