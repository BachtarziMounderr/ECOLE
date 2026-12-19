import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.identity.schemas import StrictModel


class LanguageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    name_fr: str
    native_name: str
    is_active: bool
    tts_voice_default: str | None


class LanguageIn(StrictModel):
    code: str = Field(pattern=r"^[a-z]{2,3}$")
    name_fr: str = Field(min_length=1, max_length=80)
    native_name: str = Field(min_length=1, max_length=80)
    tts_voice_default: str | None = Field(default=None, max_length=80)


class LanguagePatch(StrictModel):
    name_fr: str | None = Field(default=None, min_length=1, max_length=80)
    native_name: str | None = Field(default=None, min_length=1, max_length=80)
    is_active: bool | None = None
    tts_voice_default: str | None = Field(default=None, max_length=80)


class LevelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    rank: int
    label_fr: str
    description_fr: str


class LevelPatch(StrictModel):
    label_fr: str | None = Field(default=None, min_length=1, max_length=80)
    description_fr: str | None = Field(default=None, min_length=1, max_length=500)


class SettingsOut(BaseModel):
    lesson_pass_threshold: float
    level_up_threshold: float
    level_down_threshold: float
    level_window_lessons: int
    level_window_conversations: int
    level_reinforcement_days: int
    follow_inactive_days: int
    bridge_lookback_days: int
    ai_daily_messages_per_user: int
    conversation_retention_months: int
    audit_retention_months: int
    placement_up_threshold: float
    placement_down_threshold: float
    srs_daily_new_limit: int
    srs_daily_review_limit: int


class SettingsPatch(StrictModel):
    """Bounds are validated here; cross-field coherence is checked against stored values."""

    lesson_pass_threshold: float | None = Field(default=None, ge=1, le=100)
    level_up_threshold: float | None = Field(default=None, ge=1, le=100)
    level_down_threshold: float | None = Field(default=None, ge=0, le=99)
    level_window_lessons: int | None = Field(default=None, ge=1, le=50)
    level_window_conversations: int | None = Field(default=None, ge=1, le=50)
    level_reinforcement_days: int | None = Field(default=None, ge=1, le=90)
    follow_inactive_days: int | None = Field(default=None, ge=1, le=90)
    bridge_lookback_days: int | None = Field(default=None, ge=1, le=90)
    ai_daily_messages_per_user: int | None = Field(default=None, ge=0, le=1000)
    conversation_retention_months: int | None = Field(default=None, ge=1, le=60)
    audit_retention_months: int | None = Field(default=None, ge=12, le=120)
    placement_up_threshold: float | None = Field(default=None, ge=1, le=100)
    placement_down_threshold: float | None = Field(default=None, ge=0, le=99)
    srs_daily_new_limit: int | None = Field(default=None, ge=0, le=100)
    srs_daily_review_limit: int | None = Field(default=None, ge=1, le=1000)

    @model_validator(mode="after")
    def _not_empty(self) -> "SettingsPatch":
        if not self.model_fields_set:
            raise ValueError("no_change")
        return self


class DashboardOut(BaseModel):
    schools_active: int
    schools_suspended: int
    schools_archived: int
    school_admins: int
    teachers: int
    students_in_schools: int
    autonomous_learners: int
    students_active_30d: int
    signups_7d: int


class AuditLogOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    action: str
    actor_id: uuid.UUID | None
    actor_email: str | None
    actor_role: str | None
    school_id: uuid.UUID | None
    school_name: str | None
    target_type: str | None
    target_id: uuid.UUID | None
    metadata: dict[str, Any]
