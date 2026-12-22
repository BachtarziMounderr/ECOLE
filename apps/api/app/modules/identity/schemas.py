"""Request/response models for auth and /me (API_SPEC §3.1, §3.2)."""

import uuid
from datetime import date
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.modules.schools.appearance import Appearance

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]{3,30}$"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(StrictModel):
    login: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class SchoolRef(BaseModel):
    id: uuid.UUID
    name: str
    appearance: Appearance


class MembershipRef(BaseModel):
    school_id: uuid.UUID
    school_name: str
    appearance: Appearance


class MeOut(BaseModel):
    id: uuid.UUID
    role: str
    email: str
    username: str | None
    first_name: str
    last_name: str
    school: SchoolRef | None
    memberships: list[MembershipRef]
    ui_locale: str
    timezone: str
    must_change_password: bool
    mfa_enabled: bool
    permissions: list[str]


class LoginOut(BaseModel):
    user: MeOut | None
    must_change_password: bool
    mfa_required: bool
    mfa_setup_required: bool = False


class ProfileConfirmation(StrictModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)


class FirstLoginPasswordIn(StrictModel):
    new_password: str = Field(min_length=1, max_length=128)
    confirm: ProfileConfirmation


class SignupIn(StrictModel):
    email: EmailStr
    username: str | None = Field(default=None, pattern=USERNAME_PATTERN)
    password: str = Field(min_length=1, max_length=128)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    birth_date: date
    guardian_consent: bool = False
    guardian_email: EmailStr | None = None
    accept_terms: bool

    @field_validator("accept_terms")
    @classmethod
    def _terms(cls, value: bool) -> bool:
        if not value:
            raise ValueError("terms_not_accepted")
        return value


class PendingVerificationOut(BaseModel):
    pending_verification: bool = True


class TokenIn(StrictModel):
    token: str = Field(min_length=10, max_length=200)


class EmailIn(StrictModel):
    email: EmailStr


class ResetPasswordIn(StrictModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=1, max_length=128)


class DeleteAccountIn(StrictModel):
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class MfaSetupOut(BaseModel):
    otpauth_uri: str
    secret: str


class TotpIn(StrictModel):
    totp: str = Field(pattern=r"^\d{6}$")


class MfaVerifyIn(StrictModel):
    totp: str | None = Field(default=None, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, min_length=8, max_length=20)


class MfaEnableOut(BaseModel):
    recovery_codes: list[str]


class MfaDisableIn(StrictModel):
    password: str = Field(min_length=1, max_length=128)
    totp: str = Field(pattern=r"^\d{6}$")


_ZONES = frozenset(available_timezones())  # read once: the tzdata walk is slow


class MePatchIn(StrictModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    username: str | None = Field(default=None, pattern=USERNAME_PATTERN)
    ui_locale: str | None = Field(default=None, pattern=r"^(fr|en|de|ar)$")
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str | None) -> str | None:
        if value is not None and value not in _ZONES:
            raise ValueError("unknown time zone")
        return value
