"""Password hashing (Argon2id) and password policy (DEC-055)."""

import secrets
import string

import anyio.to_thread
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # argon2-cffi defaults = RFC 9106 low-memory Argon2id profile

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128
# Small built-in deny-list of very common passwords; extended list can be loaded later.
_COMMON = {
    "password",
    "password1",
    "password123",
    "motdepasse",
    "azerty",
    "azertyuiop",
    "qwerty",
    "qwertyuiop",
    "123456789",
    "1234567890",
    "0123456789",
    "iloveyou",
    "admin12345",
    "algerie123",
    "bienvenue1",
    "welcome123",
}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    if not password_hash:
        # Spend comparable time to avoid user-enumeration by timing.
        _hasher.hash(password)
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def password_policy_errors(password: str, *, user_inputs: tuple[str, ...] = ()) -> list[str]:
    """Return a list of error codes; empty means acceptable."""
    errors: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append("password_too_short")
    if len(password) > MAX_PASSWORD_LENGTH:
        errors.append("password_too_long")
    lowered = password.lower()
    if lowered in _COMMON or len(set(lowered)) <= 2:
        errors.append("password_too_common")
    for value in user_inputs:
        if value and len(value) >= 4 and value.lower() in lowered:
            errors.append("password_contains_personal_info")
            break
    return errors


_TEMP_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lIo")


def generate_temporary_password(length: int = 14) -> str:
    """Random temporary password (DEC-034): unambiguous characters, ≥ 12 chars."""
    return "".join(secrets.choice(_TEMP_ALPHABET) for _ in range(length))


# Argon2 is deliberately CPU/memory heavy (~50-100 ms): never run it on the event loop, or one
# class logging in at once would stall every other request. argon2-cffi releases the GIL.
async def hash_password_async(password: str) -> str:
    return await anyio.to_thread.run_sync(hash_password, password)


async def verify_password_async(password_hash: str | None, password: str) -> bool:
    return await anyio.to_thread.run_sync(verify_password, password_hash, password)
