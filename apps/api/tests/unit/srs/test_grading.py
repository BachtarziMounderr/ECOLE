"""Grade derivation (A1, SRS_ALGORITHM.md section 5)."""

from datetime import timedelta

import pytest

from app.domain.srs import (
    ExerciseType,
    NotionSignal,
    Outcome,
    ReviewInput,
    ReviewSource,
    SelfRating,
    SrsConfig,
    derive_grade,
    outcome_for_grade,
    worst_conversation_signal,
)

from .factories import T0, conversation, exercise, flashcard, free_text

CFG = SrsConfig()


@pytest.mark.parametrize(
    ("rating", "q"),
    [
        (SelfRating.AGAIN, 1),
        (SelfRating.HARD, 3),
        (SelfRating.GOOD, 4),
        (SelfRating.EASY, 5),
    ],
)
def test_flashcard_self_rating_table(rating: SelfRating, q: int) -> None:
    assert derive_grade(flashcard(T0, rating), CFG) == q


@pytest.mark.parametrize(
    ("rating", "q"),
    [
        (SelfRating.AGAIN, 1),
        (SelfRating.HARD, 3),
        (SelfRating.GOOD, 3),
        (SelfRating.EASY, 3),
    ],
)
def test_flashcard_hint_caps_grade_at_3(rating: SelfRating, q: int) -> None:
    assert derive_grade(flashcard(T0, rating, hint=True), CFG) == q


@pytest.mark.parametrize(
    ("ex_type", "fast_s", "slow_s"),
    [
        (ExerciseType.MCQ, 6, 15),
        (ExerciseType.LISTENING_MCQ, 10, 25),
        (ExerciseType.FILL_BLANK, 10, 25),
        (ExerciseType.SHORT_ANSWER, 12, 30),
        (ExerciseType.MATCHING, 20, 45),
        (ExerciseType.ORDERING, 15, 40),
    ],
)
def test_exercise_timing_thresholds(ex_type: ExerciseType, fast_s: int, slow_s: int) -> None:
    def q(ms: int | None, hint: bool = False) -> int:
        return derive_grade(exercise(T0, correct=True, ms=ms, hint=hint, ex_type=ex_type), CFG)

    assert q(0) == 5
    assert q(fast_s * 1000) == 5  # <= t_fast
    assert q(fast_s * 1000 + 1) == 4
    assert q(slow_s * 1000) == 4  # not > t_slow
    assert q(slow_s * 1000 + 1) == 3  # > t_slow
    assert q(None) == 4  # missing time is "normal"
    assert q(0, hint=True) == 3
    assert q(None, hint=True) == 3


def test_exercise_incorrect_with_partial_score() -> None:
    assert derive_grade(exercise(T0, correct=False, partial=0.5), CFG) == 2
    assert derive_grade(exercise(T0, correct=False, partial=0.9), CFG) == 2
    assert derive_grade(exercise(T0, correct=False, partial=0.49), CFG) == 1
    assert derive_grade(exercise(T0, correct=False), CFG) == 1
    assert derive_grade(exercise(T0, correct=False, ms=1000, hint=True), CFG) == 1


def test_response_time_is_clamped() -> None:
    assert derive_grade(exercise(T0, correct=True, ms=-5000), CFG) == 5
    assert derive_grade(exercise(T0, correct=True, ms=10**9), CFG) == 3


@pytest.mark.parametrize(
    ("signal", "q"),
    [(NotionSignal.ERROR, 1), (NotionSignal.LESS_NATURAL, 3), (NotionSignal.CORRECT, 4)],
)
def test_free_text_signals(signal: NotionSignal, q: int) -> None:
    assert derive_grade(free_text(T0, signal), CFG) == q


@pytest.mark.parametrize("signal", [NotionSignal.USED_WITH_ERROR, NotionSignal.NOT_USED])
def test_free_text_rejects_conversation_only_signals(signal: NotionSignal) -> None:
    with pytest.raises(ValueError):
        derive_grade(free_text(T0, signal), CFG)


@pytest.mark.parametrize(
    ("signal", "q"),
    [
        (NotionSignal.CORRECT, 4),
        (NotionSignal.USED_WITH_ERROR, 2),
        (NotionSignal.ERROR, 1),
        (NotionSignal.LESS_NATURAL, 3),
    ],
)
def test_conversation_signals(signal: NotionSignal, q: int) -> None:
    assert derive_grade(conversation(T0, signal), CFG) == q


def test_conversation_not_used_is_not_an_event() -> None:
    with pytest.raises(ValueError):
        derive_grade(conversation(T0, NotionSignal.NOT_USED), CFG)


def test_worst_conversation_signal_keeps_one_event_per_notion() -> None:
    assert worst_conversation_signal([]) is None
    assert worst_conversation_signal([NotionSignal.NOT_USED]) is None
    assert (
        worst_conversation_signal(
            [NotionSignal.CORRECT, NotionSignal.LESS_NATURAL, NotionSignal.NOT_USED]
        )
        is NotionSignal.LESS_NATURAL
    )
    assert (
        worst_conversation_signal(
            [NotionSignal.CORRECT, NotionSignal.ERROR, NotionSignal.USED_WITH_ERROR]
        )
        is NotionSignal.ERROR
    )
    assert (
        worst_conversation_signal([NotionSignal.CORRECT, NotionSignal.USED_WITH_ERROR])
        is NotionSignal.USED_WITH_ERROR
    )


def _raw(**kw: object) -> ReviewInput:
    base: dict[str, object] = {"event_id": "e", "reviewed_at": T0, "source": ReviewSource.LESSON}
    base.update(kw)
    return ReviewInput(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "review",
    [
        _raw(exercise_type=ExerciseType.FLASHCARD, source=ReviewSource.FLASHCARD),
        _raw(exercise_type=ExerciseType.MCQ),
        _raw(exercise_type=ExerciseType.FREE_TEXT),
        _raw(source=ReviewSource.CONVERSATION),
        _raw(),
    ],
)
def test_missing_signals_are_rejected(review: ReviewInput) -> None:
    with pytest.raises(ValueError):
        derive_grade(review, CFG)


def test_exercise_type_without_timing_is_rejected() -> None:
    cfg = SrsConfig(timing={})
    with pytest.raises(ValueError):
        derive_grade(exercise(T0, correct=True, ms=1000), cfg)


def test_review_input_requires_aware_datetime() -> None:
    with pytest.raises(ValueError):
        _raw(reviewed_at=T0.replace(tzinfo=None))


def test_review_input_normalizes_to_utc() -> None:
    from datetime import timezone

    local = T0.astimezone(timezone(timedelta(hours=1)))
    r = _raw(reviewed_at=local, exercise_type=ExerciseType.MCQ, correct=True)
    assert r.reviewed_at.utcoffset() == timedelta(0)
    assert r.reviewed_at == T0


@pytest.mark.parametrize(
    ("q", "outcome"),
    [
        (0, Outcome.FAILURE),
        (1, Outcome.FAILURE),
        (2, Outcome.FAILURE),
        (3, Outcome.HESITATION),
        (4, Outcome.SUCCESS),
        (5, Outcome.SUCCESS),
    ],
)
def test_outcome_for_grade(q: int, outcome: Outcome) -> None:
    assert outcome_for_grade(q) is outcome


@pytest.mark.parametrize("q", [-1, 6])
def test_outcome_for_invalid_grade(q: int) -> None:
    with pytest.raises(ValueError):
        outcome_for_grade(q)
