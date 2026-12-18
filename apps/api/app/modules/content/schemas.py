"""Content API contracts (API_SPEC §3.10)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.domain.plain_text import plain_text
from app.modules.content.models import (
    AIJobKind,
    AIJobStatus,
    BlockKind,
    ContentScope,
    ExerciseOrigin,
    ExerciseType,
    ExerciseUsage,
    ExtractionStatus,
    NotionKind,
    PublicationStatus,
    ReviewStatus,
    Skill,
)


def _required(value: str) -> str:
    cleaned = plain_text(value)
    if not cleaned:
        raise ValueError("must not be empty")
    return cleaned


def _optional(value: str | None) -> str | None:
    if value is None:
        return None
    return plain_text(value) or None


Text150 = Annotated[str, Field(max_length=150), AfterValidator(_required)]
Text200 = Annotated[str, Field(max_length=200), AfterValidator(_required)]
Text300 = Annotated[str, Field(max_length=300), AfterValidator(_required)]
Text1000 = Annotated[str, Field(max_length=1000), AfterValidator(_required)]
Text20000 = Annotated[str, Field(max_length=20000), AfterValidator(_required)]
OptionalText500 = Annotated[str | None, Field(max_length=500), AfterValidator(_optional)]
OptionalText1000 = Annotated[str | None, Field(max_length=1000), AfterValidator(_optional)]
OptionalText2000 = Annotated[str | None, Field(max_length=2000), AfterValidator(_optional)]

LanguageCode = Annotated[str, StringConstraints(min_length=2, max_length=8)]
LevelCode = Annotated[str, StringConstraints(pattern=r"^(A1|A2|B1|B2|C1|C2)$")]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- courses ------------------------------------------------------------------------------


class CourseCreate(_In):
    scope: ContentScope | None = None  # default: what the caller's role creates (§11)
    language_code: LanguageCode
    cefr_level: LevelCode
    title: Text150
    description: OptionalText2000 = None
    sequential_unlock: bool = True


class CoursePatch(_In):
    title: Text150 | None = None
    description: OptionalText2000 = None
    sequential_unlock: bool | None = None
    cefr_level: LevelCode | None = None
    # class <-> school only (content.publish_school, REQ-CNT-009)
    scope: Literal["class", "school"] | None = None


class CourseSummary(BaseModel):
    id: uuid.UUID
    scope: ContentScope
    school_id: uuid.UUID | None
    owner_id: uuid.UUID
    owner_name: str | None
    language_code: str
    cefr_level: str
    title: str
    description: str | None
    sequential_unlock: bool
    status: PublicationStatus
    source_course_id: uuid.UUID | None
    lesson_count: int
    assignment_count: int
    can_edit: bool
    published_at: datetime | None
    updated_at: datetime


class LessonSummary(BaseModel):
    id: uuid.UUID
    position: int
    title: str
    objective: str
    estimated_minutes: int | None
    status: PublicationStatus
    block_count: int
    exercise_count: int
    published_assessment_count: int


class CourseDetail(CourseSummary):
    lessons: list[LessonSummary]


class PublishProblem(BaseModel):
    lesson_id: uuid.UUID | None
    code: str
    detail: str


class AssignmentIn(_In):
    class_id: uuid.UUID
    group_id: uuid.UUID | None = None


class AssignmentOut(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    class_id: uuid.UUID
    class_name: str
    group_id: uuid.UUID | None
    group_name: str | None
    assigned_by: uuid.UUID
    assigned_at: datetime


# --- lessons and blocks -------------------------------------------------------------------


class LessonCreate(_In):
    title: Text150
    objective: Text1000
    estimated_minutes: int | None = Field(default=None, ge=1, le=240)
    position: int | None = Field(default=None, ge=0)


class LessonPatch(_In):
    title: Text150 | None = None
    objective: Text1000 | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=240)


class OrderIn(_In):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class TextBody(_In):
    text: Text20000  # markdown-lite, rendered as text by the client (never as HTML)


class ExampleBody(_In):
    text: Text1000
    translation: OptionalText1000 = None


class VocabularyItem(_In):
    term: Text200
    translation: Text300
    example: OptionalText500 = None


class VocabularyBody(_In):
    items: list[VocabularyItem] = Field(min_length=1, max_length=100)


class DocumentBody(_In):
    document_id: uuid.UUID


class AudioBody(_In):
    text: Text1000  # spoken by the browser's speech synthesis


BLOCK_BODIES: dict[BlockKind, type[_In]] = {
    BlockKind.TEXT: TextBody,
    BlockKind.EXAMPLE: ExampleBody,
    BlockKind.VOCABULARY_LIST: VocabularyBody,
    BlockKind.DOCUMENT: DocumentBody,
    BlockKind.AUDIO_TTS: AudioBody,
}


class BlockIn(_In):
    kind: BlockKind
    body: dict[str, Any]
    position: int | None = Field(default=None, ge=0)


class BlockPatch(_In):
    body: dict[str, Any]


class BlockOut(BaseModel):
    id: uuid.UUID
    lesson_id: uuid.UUID
    position: int
    kind: BlockKind
    body: dict[str, Any]


# --- exercises and notions ----------------------------------------------------------------

AuthoredUsage = Literal["practice", "assessment", "reinforcement"]


class ExerciseIn(_In):
    usage: AuthoredUsage
    type: ExerciseType
    skill: Skill
    prompt: dict[str, Any]
    answer_key: dict[str, Any]
    difficulty: int = Field(default=2, ge=1, le=5)
    points: int = Field(default=1, ge=1, le=20)
    notion_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class ExercisePatch(_In):
    usage: AuthoredUsage | None = None
    skill: Skill | None = None
    prompt: dict[str, Any] | None = None
    answer_key: dict[str, Any] | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    points: int | None = Field(default=None, ge=1, le=20)


class NotionRef(BaseModel):
    id: uuid.UUID
    kind: NotionKind
    front: str
    back: str


class ExerciseOut(BaseModel):
    id: uuid.UUID
    lesson_id: uuid.UUID | None
    usage: ExerciseUsage
    type: ExerciseType
    skill: Skill
    prompt: dict[str, Any]
    answer_key: dict[str, Any]  # authors only (learner routes never expose it)
    difficulty: int
    points: int
    origin: ExerciseOrigin
    review_status: ReviewStatus
    position: int
    source_excerpt: str | None
    notions: list[NotionRef]


class BulkPublishIn(_In):
    exercise_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class NotionIdsIn(_In):
    notion_ids: list[uuid.UUID] = Field(max_length=10)


class LessonDetail(LessonSummary):
    course_id: uuid.UUID
    can_edit: bool
    blocks: list[BlockOut]
    exercises: list[ExerciseOut]


class NotionCreate(_In):
    language_code: LanguageCode
    kind: NotionKind
    front: Text200
    back: Text300
    explanation: OptionalText2000 = None
    examples: list[Text300] = Field(default_factory=list, max_length=5)
    cefr_level: LevelCode | None = None
    base_difficulty: int = Field(default=2, ge=1, le=5)


class NotionOut(BaseModel):
    id: uuid.UUID
    language_code: str
    kind: NotionKind
    scope: ContentScope
    front: str
    back: str
    explanation: str | None
    examples: list[str]
    cefr_level: str | None
    base_difficulty: int


class LibraryIn(_In):
    course_ids: list[uuid.UUID] = Field(max_length=500)


class LibraryCourse(BaseModel):
    id: uuid.UUID
    title: str
    language_code: str
    cefr_level: str
    status: PublicationStatus
    granted: bool


class DocumentOut(BaseModel):
    id: uuid.UUID
    scope: ContentScope
    original_filename: str
    size_bytes: int
    page_count: int
    extraction_status: ExtractionStatus
    error_code: str | None
    owner_id: uuid.UUID
    created_at: datetime
    can_delete: bool


class DownloadUrlOut(BaseModel):
    url: str
    expires_at: datetime


class DocumentTextOut(BaseModel):
    extracted_text: str


GeneratedType = Literal[
    "mcq", "fill_blank", "matching", "ordering", "short_answer", "free_text", "listening_mcq"
]


def _default_types() -> list[GeneratedType]:
    return ["mcq", "fill_blank"]


class AIJobParams(_In):
    count: int = Field(default=5, ge=1, le=20)
    types: list[GeneratedType] = Field(default_factory=_default_types, min_length=1)
    usage: Literal["practice", "assessment"] = "practice"
    skill: Skill | None = None


class AIJobIn(_In):
    kind: AIJobKind
    source: Literal["lesson_text", "document"]
    document_id: uuid.UUID | None = None
    params: AIJobParams = Field(default_factory=AIJobParams)


class AIJobOut(BaseModel):
    id: uuid.UUID
    lesson_id: uuid.UUID
    kind: AIJobKind
    status: AIJobStatus
    source_document_id: uuid.UUID | None
    params: dict[str, Any]
    result_summary: dict[str, Any]
    error_code: str | None
    prompt_version: str
    created_at: datetime
    finished_at: datetime | None
