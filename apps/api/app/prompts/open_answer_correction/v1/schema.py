"""Structured output of `open_answer_correction` v1 (AI_ARCHITECTURE §7.3).

The model only describes what it sees (criteria met, errors found); the backend computes the
score from it (DEC-069)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class CriterionResult(_Out):
    index: int = Field(ge=0, le=5)
    met: bool
    comment_fr: str = Field(default="", max_length=300)


class TextCorrection(_Out):
    original: str = Field(min_length=1, max_length=300)
    corrected: str = Field(min_length=1, max_length=300)
    category: Literal["grammar", "lexical", "syntax", "spelling", "less_natural"]
    explanation_fr: str = Field(default="", max_length=300)


class OpenAnswerCorrection(_Out):
    on_topic: bool
    criteria: list[CriterionResult] = Field(default_factory=list, max_length=6)
    corrections: list[TextCorrection] = Field(default_factory=list, max_length=10)
    feedback_fr: str = Field(default="", max_length=800)
