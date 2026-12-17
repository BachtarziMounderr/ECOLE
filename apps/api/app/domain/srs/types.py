"""Value types of the SRS engine (inputs, state, enums): pure data plus validation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum


class Status(StrEnum):
    """Pedagogical status of a learner x notion (A9)."""

    NEW = "new"
    LEARNING = "learning"
    REVIEW = "review"
    MASTERED = "mastered"
    FRAGILE = "fragile"
    SUSPENDED = "suspended"


class Outcome(StrEnum):
    """Outcome class of a grade: q < 3 failure, q == 3 hesitation, q > 3 success."""

    FAILURE = "failure"
    HESITATION = "hesitation"
    SUCCESS = "success"


class SelfRating(StrEnum):
    """Flashcard self-assessment buttons (section 5.1)."""

    AGAIN = "again"
    HARD = "hard"
    GOOD = "good"
    EASY = "easy"


class ExerciseType(StrEnum):
    """Exercise types (DEC-025)."""

    MCQ = "mcq"
    FILL_BLANK = "fill_blank"
    MATCHING = "matching"
    ORDERING = "ordering"
    SHORT_ANSWER = "short_answer"
    FREE_TEXT = "free_text"
    LISTENING_MCQ = "listening_mcq"
    FLASHCARD = "flashcard"


class ReviewSource(StrEnum):
    """Where a review signal comes from (A10)."""

    LESSON = "lesson"  # P1 lesson exercise
    TRAINING = "training"  # AI training on demand (DEC-026)
    FLASHCARD = "flashcard"  # flashcard deck review
    CORRECTION = "correction"  # AI-corrected free answer
    CONVERSATION = "conversation"  # P2 conversation (bridge DEC-028)


class NotionSignal(StrEnum):
    """Validated per-notion signal produced by the backend from AI output (sections 5.3, 5.4)."""

    CORRECT = "correct"  # evaluated / used correctly
    LESS_NATURAL = "less_natural"
    USED_WITH_ERROR = "used_with_error"  # conversation target notion used with an error
    ERROR = "error"  # grammar / lexical / syntax error on the notion
    NOT_USED = "not_used"  # conversation only: produces no event


def ensure_utc(value: datetime, name: str = "datetime") -> datetime:
    """Reject naive datetimes and normalize aware ones to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(UTC)


def days_between(start: datetime, end: datetime) -> float:
    """Signed number of (fractional) days from ``start`` to ``end``."""
    return (end - start) / timedelta(days=1)


@dataclass(frozen=True, slots=True)
class ReviewInput:
    """One append-only review event, as recorded (client UUID v7 ``event_id``).

    Which fields are required depends on the source/exercise type, see ``derive_grade``.
    """

    event_id: str
    reviewed_at: datetime
    source: ReviewSource
    exercise_type: ExerciseType | None = None
    correct: bool | None = None
    partial_score: float | None = None
    response_time_ms: int | None = None
    hint_used: bool = False
    self_rating: SelfRating | None = None
    signal: NotionSignal | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "reviewed_at", ensure_utc(self.reviewed_at, "reviewed_at"))


@dataclass(frozen=True, slots=True)
class CardState:
    """SRS state of one learner x notion (projection of its review events, section 6.1).

    ``recent_errors`` / ``recent_lapses`` hold the timestamps of failures still inside their
    windows (``error_window_days`` / ``fragile_lapse_window_days``); older ones are pruned.
    """

    easiness: float
    interval_days: float
    repetitions: int
    lapses: int
    error_count: int
    recent_errors: tuple[datetime, ...]
    recent_lapses: tuple[datetime, ...]
    status: Status
    due_at: datetime | None
    last_reviewed_at: datetime | None
    last_event_outcome: Outcome | None
    consecutive_successes: int
    first_seen_at: datetime
