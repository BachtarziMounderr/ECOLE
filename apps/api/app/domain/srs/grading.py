"""Grade derivation (A1, SRS_ALGORITHM.md §5): the grade q in 0..5 is never typed by anyone.

Dispatch: ``source == CONVERSATION`` -> §5.4; otherwise by ``exercise_type``: ``flashcard`` ->
§5.1, ``free_text`` -> §5.3, any type with timing thresholds -> §5.2.

Interpretation notes:
- The hint cap (``q = min(q, 3)``) is applied to flashcards and to correct deterministic
  exercises (as documented); AI-graded signals (§5.3/§5.4) ignore ``hint_used``.
- q = 0 is never produced by derivation; it remains a valid input of the SM-2 formula.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from .config import SrsConfig
from .types import ExerciseType, NotionSignal, Outcome, ReviewInput, ReviewSource, SelfRating

_SELF_RATING_GRADE: Mapping[SelfRating, int] = {
    SelfRating.AGAIN: 1,
    SelfRating.HARD: 3,
    SelfRating.GOOD: 4,
    SelfRating.EASY: 5,
}

_FREE_TEXT_GRADE: Mapping[NotionSignal, int] = {
    NotionSignal.ERROR: 1,
    NotionSignal.LESS_NATURAL: 3,
    NotionSignal.CORRECT: 4,
}

_CONVERSATION_GRADE: Mapping[NotionSignal, int] = {
    NotionSignal.ERROR: 1,
    NotionSignal.USED_WITH_ERROR: 2,
    NotionSignal.LESS_NATURAL: 3,
    NotionSignal.CORRECT: 4,
}

HINT_GRADE_CAP = 3
PARTIAL_SCORE_THRESHOLD = 0.5


def outcome_for_grade(q: int) -> Outcome:
    """Map a grade to its outcome class."""
    if not 0 <= q <= 5:
        raise ValueError(f"grade must be within 0..5, got {q}")
    if q < 3:
        return Outcome.FAILURE
    if q == 3:
        return Outcome.HESITATION
    return Outcome.SUCCESS


def derive_grade(review: ReviewInput, config: SrsConfig) -> int:
    """Derive q (0..5) from the recorded signals of a review event."""
    if review.source is ReviewSource.CONVERSATION:
        return _signal_grade(review.signal, _CONVERSATION_GRADE, "conversation")
    if review.exercise_type is ExerciseType.FLASHCARD:
        return _flashcard_grade(review)
    if review.exercise_type is ExerciseType.FREE_TEXT:
        return _signal_grade(review.signal, _FREE_TEXT_GRADE, "free_text")
    if review.exercise_type is None:
        raise ValueError("exercise_type is required outside conversations")
    return _exercise_grade(review, review.exercise_type, config)


def worst_conversation_signal(signals: Iterable[NotionSignal]) -> NotionSignal | None:
    """Collapse all signals of one notion in one conversation into at most one (§5.4).

    Returns the signal with the lowest grade, or ``None`` when the notion was not used
    (no event must be recorded).
    """
    usable = [s for s in signals if s in _CONVERSATION_GRADE]
    if not usable:
        return None
    return min(usable, key=lambda s: _CONVERSATION_GRADE[s])


def _flashcard_grade(review: ReviewInput) -> int:
    if review.self_rating is None:
        raise ValueError("flashcard review requires self_rating")
    q = _SELF_RATING_GRADE[review.self_rating]
    return min(q, HINT_GRADE_CAP) if review.hint_used else q


def _signal_grade(signal: NotionSignal | None, table: Mapping[NotionSignal, int], kind: str) -> int:
    if signal is None or signal not in table:
        raise ValueError(f"{kind} review requires one of {sorted(table)}; got {signal!r}")
    return table[signal]


def _exercise_grade(review: ReviewInput, exercise_type: ExerciseType, config: SrsConfig) -> int:
    thresholds = config.timing.get(exercise_type)
    if thresholds is None:
        raise ValueError(f"no timing thresholds configured for exercise type {exercise_type}")
    if review.correct is None:
        raise ValueError("deterministic exercise review requires 'correct'")
    if not review.correct:
        partial = review.partial_score
        return 2 if partial is not None and partial >= PARTIAL_SCORE_THRESHOLD else 1
    if review.hint_used:
        return HINT_GRADE_CAP
    if review.response_time_ms is None:
        return 4
    seconds = min(max(review.response_time_ms, 0), config.max_response_time_ms) / 1000
    if seconds > thresholds.slow_seconds:
        return 3
    if seconds <= thresholds.fast_seconds:
        return 5
    return 4
