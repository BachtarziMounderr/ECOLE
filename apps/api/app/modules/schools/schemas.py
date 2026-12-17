import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.identity.schemas import StrictModel

SLUG = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
SchoolStatusLiteral = Literal["active", "suspended", "archived"]


class SchoolCreate(StrictModel):
    name: str = Field(min_length=2, max_length=150)
    slug: str = Field(min_length=3, max_length=80, pattern=SLUG)
    contact_email: EmailStr | None = None
    timezone: str = Field(default="Africa/Algiers", max_length=64)
    languages: list[str] = Field(min_length=1, max_length=10)


class SchoolPatch(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    contact_email: EmailStr | None = None
    status: SchoolStatusLiteral | None = None


class SchoolSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    status: str
    students_count: int
    teachers_count: int
    created_at: datetime


class SchoolDetail(SchoolSummary):
    contact_email: str | None
    timezone: str
    languages: list[str]
    admins_count: int
    classes_count: int


class AdminCreate(StrictModel):
    email: EmailStr
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)


class AdminPatch(StrictModel):
    status: Literal["active", "suspended"]


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    first_name: str
    last_name: str
    status: str
    mfa_enabled: bool
    last_login_at: datetime | None
