"""Structured output of `content_generation` v1 (AI_ARCHITECTURE §7.4).

Only the shape is checked here; every exercise is then revalidated by the schema of its type
(app/domain/exercises.py) and anchored in the source text before anything is stored."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.content.models import NotionKind

Key = Annotated[str, Field(min_length=1, max_length=80)]


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class GeneratedExercise(_Out):
    type: Literal[
        "mcq", "fill_blank", "matching", "ordering", "short_answer", "free_text", "listening_mcq"
    ]
    skill: Literal["vocabulary", "grammar", "reading", "listening", "writing"]
    difficulty: int = Field(ge=1, le=5)
    prompt: dict[str, Any]
    answer_key: dict[str, Any]
    notion_keys: list[Key] = Field(default_factory=list, max_length=4)
    source_excerpt: str = Field(min_length=1, max_length=500)


class GeneratedFlashcard(_Out):
    front: str = Field(min_length=1, max_length=200)
    back: str = Field(min_length=1, max_length=300)
    example: str | None = Field(default=None, max_length=300)
    notion_key: Key


class GeneratedNotion(_Out):
    kind: NotionKind
    key: Key
    front: str = Field(min_length=1, max_length=200)
    back: str = Field(min_length=1, max_length=300)
    explanation_fr: str = Field(default="", max_length=600)
    cefr_level: Literal["A1", "A2", "B1", "B2", "C1", "C2"] | None = None
    base_difficulty: int = Field(default=2, ge=1, le=5)


class GenerationOutput(_Out):
    exercises: list[GeneratedExercise] = Field(default_factory=list, max_length=20)
    flashcards: list[GeneratedFlashcard] = Field(default_factory=list, max_length=30)
    notions: list[GeneratedNotion] = Field(default_factory=list, max_length=20)
    warnings: list[Annotated[str, Field(max_length=200)]] = Field(
        default_factory=list, max_length=10
    )
