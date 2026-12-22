import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.modules.identity.schemas import SignupIn, StrictModel
from app.modules.schools.appearance import Accent, Appearance, Photo

Cefr = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
Permission = Literal[
    "students.create", "students.import_csv", "students.invite", "content.publish_school"
]


class SchoolDashboardOut(BaseModel):
    students_active: int
    students_pending_activation: int
    students_total: int
    teachers: int
    classes: int
    active_codes: int
    imports_to_confirm: int


class SchoolLanguageOut(BaseModel):
    code: str
    name_fr: str
    is_active: bool


class SchoolLanguagesIn(StrictModel):
    languages: list[str] = Field(min_length=1, max_length=10)


class SchoolOut(BaseModel):
    id: uuid.UUID
    name: str
    contact_email: str | None
    timezone: str
    languages: list[SchoolLanguageOut]
    appearance: Appearance


class AppearanceIn(StrictModel):
    accent: Accent
    photo: Photo


class SchoolSettingsIn(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    appearance: AppearanceIn | None = None
    contact_email: EmailStr | None = None
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


# --- people -----------------------------------------------------------------------------------


class PersonIn(StrictModel):
    email: EmailStr
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)


class ClassRef(BaseModel):
    id: uuid.UUID
    name: str
    language_code: str
    cefr_level: str


class TeacherOut(BaseModel):
    id: uuid.UUID
    email: str
    first_name: str
    last_name: str
    status: str
    permissions: list[str]
    classes: list[ClassRef]
    last_login_at: datetime | None


class TeacherPatch(StrictModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    status: Literal["active", "suspended"] | None = None


class PermissionsIn(StrictModel):
    permissions: list[Permission] = Field(max_length=4)


class StudentCreate(PersonIn):
    class_id: uuid.UUID
    group_id: uuid.UUID | None = None
    language_code: str | None = Field(default=None, max_length=8)  # must match the class
    start_level: Cefr | None = None  # default: the class level
    student_number: str | None = Field(default=None, max_length=50)
    guardian_consent_attested: bool = False


class StudentOut(BaseModel):
    id: uuid.UUID
    email: str
    first_name: str
    last_name: str
    status: str  # account status
    membership_status: str
    student_number: str | None
    classes: list[ClassRef]
    joined_at: datetime
    # Activity in this school's class languages only; no global login time (DEC-006).
    last_activity_at: datetime | None


class StudentCreated(BaseModel):
    student: StudentOut
    account: Literal["created", "linked"]


class StudentPatch(StrictModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    student_number: str | None = Field(default=None, max_length=50)


class LeaveIn(StrictModel):
    reason: str | None = Field(default=None, max_length=300)


# --- classes ----------------------------------------------------------------------------------


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    members_count: int


class TeacherRef(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str


class ClassOut(BaseModel):
    id: uuid.UUID
    name: str
    language_code: str
    cefr_level: str
    description: str | None
    academic_year: str | None
    status: str
    teachers: list[TeacherRef]
    students_count: int
    groups: list[GroupOut]
    created_by: uuid.UUID | None = None


class ClassCreate(StrictModel):
    name: str = Field(min_length=1, max_length=120)
    language_code: str = Field(min_length=2, max_length=8)
    cefr_level: Cefr
    description: str | None = Field(default=None, max_length=1000)
    academic_year: str | None = Field(default=None, max_length=20)
    teacher_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)


class TeacherClassCreate(StrictModel):
    """A teacher opens a class (« un cours ») of their own: language and level (DEC-084)."""

    name: str = Field(min_length=1, max_length=120)
    language_code: str = Field(min_length=2, max_length=8)
    cefr_level: Cefr
    description: str | None = Field(default=None, max_length=1000)


class ClassPatch(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    cefr_level: Cefr | None = None
    description: str | None = Field(default=None, max_length=1000)
    academic_year: str | None = Field(default=None, max_length=20)
    status: Literal["active", "archived"] | None = None


class TeacherIdsIn(StrictModel):
    teacher_ids: list[uuid.UUID] = Field(max_length=20)


class EnrollIn(StrictModel):
    user_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    group_id: uuid.UUID | None = None


class GroupIn(StrictModel):
    name: str = Field(min_length=1, max_length=120)


class MembersIn(StrictModel):
    user_ids: list[uuid.UUID] = Field(max_length=500)


class StudentInClass(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    email: str
    status: str
    group_ids: list[uuid.UUID]
    enrolled_at: datetime


# --- invitation codes -------------------------------------------------------------------------


class InvitationCreate(StrictModel):
    class_id: uuid.UUID
    group_id: uuid.UUID | None = None
    expires_at: datetime
    max_uses: int = Field(ge=1, le=500)  # DB check (API_SPEC said 1000)


class InvitationRegenerate(StrictModel):
    expires_at: datetime | None = None
    max_uses: int | None = Field(default=None, ge=1, le=500)


class InvitationOut(BaseModel):
    id: uuid.UUID
    code: str
    class_: ClassRef = Field(serialization_alias="class")
    group_id: uuid.UUID | None
    group_name: str | None
    expires_at: datetime
    max_uses: int
    use_count: int
    status: Literal["active", "expired", "exhausted", "inactive"]
    created_at: datetime


class InvitationUseOut(BaseModel):
    user_id: uuid.UUID
    first_name: str
    last_name: str
    used_at: datetime


class InvitationPreview(BaseModel):
    valid: bool
    school_name: str | None = None
    class_name: str | None = None
    language_code: str | None = None


class JoinIn(SignupIn):
    code: str = Field(min_length=4, max_length=40)


class JoinPendingOut(BaseModel):
    pending_verification: bool = True
    school_name: str
    class_name: str


class JoinCodeIn(StrictModel):
    code: str = Field(min_length=4, max_length=40)


class JoinedOut(BaseModel):
    school_id: uuid.UUID
    school_name: str
    class_id: uuid.UUID
    class_name: str
    group_name: str | None


# --- CSV imports ------------------------------------------------------------------------------


class ImportRowOut(BaseModel):
    line: int
    data: dict[str, str]
    status: Literal["valid", "error", "duplicate_in_file", "existing_account_will_link"]
    errors: list[dict[str, str]]


class ImportOut(BaseModel):
    id: uuid.UUID
    filename: str
    status: str
    total_rows: int
    valid_rows: int
    error_rows: int
    rows: list[ImportRowOut]
    result: dict[str, int]
    created_at: datetime


class ImportSummary(BaseModel):
    id: uuid.UUID
    filename: str
    status: str
    total_rows: int
    valid_rows: int
    error_rows: int
    created_at: datetime


class ImportConfirmIn(StrictModel):
    skip_error_rows: bool = False
    # DEC-040: the school attests it collected parental consent for minors (stored, timestamped,
    # on every membership the import creates).
    guardian_consent_attested: bool = False


# --- learner side -----------------------------------------------------------------------------


class MembershipClassOut(BaseModel):
    id: uuid.UUID
    name: str
    language_code: str
    cefr_level: str
    teachers: list[str]


class MembershipOut(BaseModel):
    school_id: uuid.UUID
    school_name: str
    joined_at: datetime
    classes: list[MembershipClassOut]
