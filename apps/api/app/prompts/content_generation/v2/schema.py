"""Structured output of `content_generation` v2: unchanged from v1 (only the instructions
changed), re-exported so each prompt version names its own schema."""

from app.prompts.content_generation.v1.schema import (
    GeneratedExercise,
    GeneratedFlashcard,
    GeneratedNotion,
    GenerationOutput,
)

__all__ = ["GeneratedExercise", "GeneratedFlashcard", "GeneratedNotion", "GenerationOutput"]
