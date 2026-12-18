"""`practice_generation` v1 reuses the content generation output schema."""

from app.prompts.content_generation.v2.schema import GeneratedExercise, GenerationOutput

__all__ = ["GeneratedExercise", "GenerationOutput"]
