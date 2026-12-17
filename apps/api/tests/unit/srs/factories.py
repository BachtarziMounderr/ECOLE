"""Test helpers to build SRS inputs and states concisely."""

from __future__ import annotations

import itertools
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from app.domain.srs import (
    CardState,
    ExerciseType,
    NotionSignal,
    ReviewInput,
    ReviewSource,
    SelfRating,
    SrsConfig,
    new_card_state,
)

T0 = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
NO_FUZZ = SrsConfig(fuzz_ratio=0.0)

_ids = itertools.count()


def day(d: float, minutes: float = 0.0) -> datetime:
    return T0 + timedelta(days=d, minutes=minutes)


def _next_id() -> str:
    return f"evt-{next(_ids):06d}"


def flashcard(
    when: datetime, rating: SelfRating, *, hint: bool = False, event_id: str | None = None
) -> ReviewInput:
    return ReviewInput(
        event_id=event_id or _next_id(),
        reviewed_at=when,
        source=ReviewSource.FLASHCARD,
        exercise_type=ExerciseType.FLASHCARD,
        self_rating=rating,
        hint_used=hint,
    )


def exercise(
    when: datetime,
    *,
    correct: bool,
    ms: int | None = None,
    hint: bool = False,
    partial: float | None = None,
    ex_type: ExerciseType = ExerciseType.MCQ,
    event_id: str | None = None,
) -> ReviewInput:
    return ReviewInput(
        event_id=event_id or _next_id(),
        reviewed_at=when,
        source=ReviewSource.LESSON,
        exercise_type=ex_type,
        correct=correct,
        response_time_ms=ms,
        hint_used=hint,
        partial_score=partial,
    )


def conversation(
    when: datetime, signal: NotionSignal, *, event_id: str | None = None
) -> ReviewInput:
    return ReviewInput(
        event_id=event_id or _next_id(),
        reviewed_at=when,
        source=ReviewSource.CONVERSATION,
        signal=signal,
    )


def free_text(when: datetime, signal: NotionSignal) -> ReviewInput:
    return ReviewInput(
        event_id=_next_id(),
        reviewed_at=when,
        source=ReviewSource.CORRECTION,
        exercise_type=ExerciseType.FREE_TEXT,
        signal=signal,
    )


_GRADE_TO_RATING = {
    1: SelfRating.AGAIN,
    3: SelfRating.HARD,
    4: SelfRating.GOOD,
    5: SelfRating.EASY,
}


def graded(when: datetime, q: int, *, event_id: str | None = None) -> ReviewInput:
    """Build an input whose derived grade is exactly ``q`` (1..5)."""
    if q == 2:
        return exercise(when, correct=False, partial=0.6, event_id=event_id)
    return flashcard(when, _GRADE_TO_RATING[q], event_id=event_id)


def make_state(**overrides: Any) -> CardState:
    return replace(new_card_state(T0), **overrides)
