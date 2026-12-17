"""apply_review / new_card_state: SM-2 core and adaptations A2-A9 (SRS_ALGORITHM.md section 6-7)."""

import itertools
import math
import random
from dataclasses import replace
from datetime import timedelta

import pytest

from app.domain.srs import (
    CardState,
    NotionSignal,
    Outcome,
    SelfRating,
    SrsConfig,
    Status,
    apply_review,
    deterministic_fuzz,
    effective_base,
    new_card_state,
    recompute_status,
    suspend,
    unsuspend,
)

from .factories import (
    NO_FUZZ,
    T0,
    conversation,
    day,
    exercise,
    flashcard,
    graded,
    make_state,
)

GOOD = SelfRating.GOOD
EASY = SelfRating.EASY
HARD = SelfRating.HARD
AGAIN = SelfRating.AGAIN


# --- A2: initial state -------------------------------------------------------------------


@pytest.mark.parametrize(("difficulty", "ef"), [(1, 2.8), (2, 2.65), (3, 2.5), (4, 2.35), (5, 2.2)])
def test_initial_ef_depends_on_base_difficulty(difficulty: int, ef: float) -> None:
    s = new_card_state(T0, difficulty)
    assert s.easiness == pytest.approx(ef)
    assert s.status is Status.NEW
    assert s.repetitions == 0
    assert s.interval_days == 0
    assert s.due_at == T0
    assert s.first_seen_at == T0
    assert s.last_reviewed_at is None
    assert s.last_event_outcome is None


def test_initial_ef_is_clamped() -> None:
    cfg = SrsConfig(difficulty_ef_step=1.0)
    assert new_card_state(T0, 1, cfg).easiness == cfg.max_ef
    assert new_card_state(T0, 5, cfg).easiness == cfg.min_ef


@pytest.mark.parametrize("difficulty", [0, 6])
def test_invalid_base_difficulty(difficulty: int) -> None:
    with pytest.raises(ValueError):
        new_card_state(T0, difficulty)


def test_new_card_state_requires_aware_datetime() -> None:
    with pytest.raises(ValueError):
        new_card_state(T0.replace(tzinfo=None))


def test_apply_review_on_missing_state_uses_base_difficulty() -> None:
    s = apply_review(None, flashcard(T0, GOOD), notion_base_difficulty=5, config=NO_FUZZ)
    assert s.easiness == pytest.approx(2.2)
    assert s.first_seen_at == T0
    assert s.repetitions == 1


# --- Reference SM-2 with neutral parameters ---------------------------------------------

NEUTRAL = SrsConfig(
    max_ef=10.0,
    hesitation_factor=1.0,
    easy_bonus=1.0,
    hesitation_second_interval_days=6.0,
    error_penalty_per_error=0.0,
    fuzz_ratio=0.0,
    relearn_window_minutes=0.0,
    max_interval_days=1_000_000.0,
)


def _sm2_reference(grades: list[int]) -> list[float]:
    ef, n, interval, out = 2.5, 0, 0.0, []
    for q in grades:
        ef = max(1.3, ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)))
        if q < 3:
            n, interval = 0, 1.0
        else:
            n += 1
            interval = 1.0 if n == 1 else 6.0 if n == 2 else interval * ef
        out.append(interval)
    return out


@pytest.mark.parametrize(
    "grades",
    [[4, 4, 4, 4, 4], [5, 5, 5, 5, 5], [4, 5, 4, 5, 4], [4, 4, 4, 1, 4, 4, 4], [5, 4, 4, 5, 5]],
)
def test_neutral_params_reproduce_sm2(grades: list[int]) -> None:
    state: CardState | None = None
    when = T0
    got = []
    for q in grades:
        state = apply_review(state, graded(when, q), config=NEUTRAL)
        got.append(state.interval_days)
        when = state.due_at  # on time
    assert got == pytest.approx(_sm2_reference(grades))


@pytest.mark.parametrize(("q", "delta"), [(5, 0.10), (4, 0.0), (3, -0.14), (2, -0.32), (1, -0.54)])
def test_ef_delta_per_grade(q: int, delta: float) -> None:
    cfg = SrsConfig(min_ef=1.0, max_ef=4.0)
    s = make_state(easiness=2.5)
    s = apply_review(s, graded(T0, q), config=cfg)
    assert s.easiness == pytest.approx(2.5 + delta)


# --- Worked examples (section 7) --------------------------------------------------------


def test_worked_example_1_easy_notion() -> None:
    s = new_card_state(T0, 2, NO_FUZZ)
    assert s.easiness == pytest.approx(2.65)

    s = apply_review(s, flashcard(day(0), GOOD), config=NO_FUZZ)
    assert (s.easiness, s.repetitions, s.interval_days) == (pytest.approx(2.65), 1, 1.0)
    assert s.status is Status.LEARNING

    s = apply_review(s, flashcard(day(1), GOOD), config=NO_FUZZ)
    assert (s.repetitions, s.interval_days) == (2, 6.0)
    assert s.status is Status.REVIEW

    s = apply_review(s, flashcard(day(7), GOOD), config=NO_FUZZ)
    assert s.repetitions == 3
    assert s.interval_days == pytest.approx(15.9)
    assert s.status is Status.REVIEW

    assert s.due_at is not None
    s = apply_review(s, flashcard(s.due_at, EASY), config=NO_FUZZ)  # on time (~J23)
    assert s.easiness == pytest.approx(2.75)
    assert s.repetitions == 4
    assert s.interval_days == pytest.approx(50.3, abs=0.05)
    assert s.status is Status.MASTERED


def test_worked_example_2_past_simple_with_conversation_error() -> None:
    cfg = SrsConfig()  # default params; intervals stay < 7 days so no fuzz
    s = new_card_state(T0, 3, cfg)

    s = apply_review(s, exercise(day(0), correct=True, ms=3_000), config=cfg)  # q=5
    assert (s.easiness, s.repetitions, s.lapses, s.interval_days) == (
        pytest.approx(2.60),
        1,
        0,
        1.0,
    )

    s = apply_review(s, exercise(day(1), correct=True, ms=20_000), config=cfg)  # q=3
    assert (s.easiness, s.repetitions, s.interval_days) == (pytest.approx(2.46), 2, 3.0)
    assert s.last_event_outcome is Outcome.HESITATION

    s = apply_review(s, conversation(day(2), NotionSignal.ERROR), config=cfg)  # q=1
    assert (s.easiness, s.repetitions, s.lapses, s.interval_days) == (
        pytest.approx(1.92),
        0,
        1,
        1.0,
    )
    due_after_lapse = s.due_at
    assert due_after_lapse == day(3)

    s = apply_review(s, flashcard(day(2, minutes=5), GOOD), config=cfg)  # A6 relearn
    assert (s.easiness, s.repetitions, s.lapses, s.interval_days) == (
        pytest.approx(1.92),
        0,
        1,
        1.0,
    )
    assert s.due_at == due_after_lapse
    assert s.last_reviewed_at == day(2, minutes=5)

    s = apply_review(s, flashcard(day(3), GOOD), config=cfg)
    assert (s.easiness, s.repetitions, s.lapses, s.interval_days) == (
        pytest.approx(1.92),
        1,
        1,
        1.0,  # 1 / 1.15 floored to 1
    )

    s = apply_review(s, exercise(day(4), correct=True, ms=10_000), config=cfg)  # q=4
    assert s.repetitions == 2
    assert s.interval_days == pytest.approx(6 / 1.15)
    assert s.error_count == 1
    assert s.status is Status.REVIEW


def test_worked_example_3_late_review() -> None:
    s = make_state(
        easiness=2.5,
        interval_days=10.0,
        repetitions=2,
        last_reviewed_at=day(0),
        due_at=day(10),
        last_event_outcome=Outcome.SUCCESS,
        consecutive_successes=2,
        status=Status.REVIEW,
    )
    s = apply_review(s, flashcard(day(20), GOOD), config=NO_FUZZ)
    assert s.interval_days == pytest.approx(37.5)
    assert s.due_at == day(57.5)


# --- A4: effective base -----------------------------------------------------------------


def test_effective_base() -> None:
    assert effective_base(10.0, None, 0.5) == 10.0
    assert effective_base(10.0, 10.0, 0.5) == 10.0
    assert effective_base(10.0, 20.0, 0.5) == 15.0
    assert effective_base(10.0, 4.0, 0.5) == 4.0
    assert effective_base(10.0, 0.2, 0.5) == 1.0


def _review_state(interval: float, ef: float = 2.5) -> CardState:
    return make_state(
        easiness=ef,
        interval_days=interval,
        repetitions=2,
        last_reviewed_at=day(0),
        due_at=day(interval),
        last_event_outcome=Outcome.SUCCESS,
        consecutive_successes=2,
        status=Status.REVIEW,
    )


def test_early_review_uses_real_elapsed_but_never_regresses() -> None:
    s = apply_review(_review_state(10.0, ef=2.8), flashcard(day(5), GOOD), config=NO_FUZZ)
    assert s.interval_days == pytest.approx(14.0)  # 5 * 2.8
    s = apply_review(_review_state(10.0), flashcard(day(0.5), GOOD), config=NO_FUZZ)
    assert s.interval_days == pytest.approx(10.0)  # max(1 * 2.5, 10)


# --- A5: hesitation / easy bonus --------------------------------------------------------


def test_hesitation_and_easy_factors() -> None:
    cfg = SrsConfig(fuzz_ratio=0.0, min_ef=1.0, max_ef=4.0)
    hard = apply_review(_review_state(10.0), flashcard(day(10), HARD), config=cfg)
    good = apply_review(_review_state(10.0), flashcard(day(10), GOOD), config=cfg)
    easy = apply_review(_review_state(10.0), flashcard(day(10), EASY), config=cfg)
    assert hard.interval_days == pytest.approx(max(10 * 2.36 * 0.8, 10.0))
    assert good.interval_days == pytest.approx(25.0)
    assert easy.interval_days == pytest.approx(10 * 2.6 * 1.15)
    assert hard.interval_days <= good.interval_days <= easy.interval_days


def test_second_interval_is_3_days_on_hesitation() -> None:
    s = apply_review(None, flashcard(day(0), GOOD), config=NO_FUZZ)
    s = apply_review(s, flashcard(day(1), HARD), config=NO_FUZZ)
    assert s.interval_days == 3.0


# --- Failure (lapse) --------------------------------------------------------------------


def test_failure_resets_repetitions_and_interval() -> None:
    s = apply_review(_review_state(30.0), flashcard(day(30), AGAIN), config=NO_FUZZ)
    assert s.repetitions == 0
    assert s.interval_days == 1.0
    assert s.lapses == 1
    assert s.error_count == 1
    assert s.recent_errors == (day(30),)
    assert s.recent_lapses == (day(30),)
    assert s.consecutive_successes == 0
    assert s.due_at == day(31)
    assert s.last_event_outcome is Outcome.FAILURE
    assert s.status is Status.LEARNING


# --- EF bounds, invariants --------------------------------------------------------------


@pytest.mark.parametrize("seed", range(25))
def test_ef_and_interval_bounds_hold_for_random_histories(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311 - deterministic test data
    cfg = SrsConfig()
    state: CardState | None = None
    when = T0
    for _ in range(60):
        when += timedelta(minutes=rng.choice([1, 5, 30, 600, 1440, 4000, 30000]))
        state = apply_review(
            state, graded(when, rng.randint(1, 5)), config=cfg, fuzz_seed=f"card-{seed}"
        )
        assert cfg.min_ef <= state.easiness <= cfg.max_ef
        assert cfg.min_interval_days <= state.interval_days <= cfg.max_interval_days
        assert state.due_at is not None and state.last_reviewed_at is not None
        assert state.due_at > state.last_reviewed_at


def test_ef_floor_and_ceiling() -> None:
    s: CardState | None = None
    when = T0
    for _ in range(10):
        s = apply_review(s, graded(when, 1), config=NO_FUZZ)
        when += timedelta(days=2)
    assert s is not None and s.easiness == pytest.approx(1.3)
    s = None
    when = T0
    for _ in range(10):
        s = apply_review(s, graded(when, 5), config=NO_FUZZ)
        assert s.due_at is not None
        when = s.due_at
    assert s is not None and s.easiness == pytest.approx(2.8)


# --- A3: error frequency penalty --------------------------------------------------------


@pytest.mark.parametrize("k", range(7))
def test_error_penalty_decreases_interval_and_is_capped(k: int) -> None:
    errors = tuple(day(10 - i - 1) for i in range(k))  # all within the last 30 days
    s = replace(_review_state(10.0), recent_errors=errors)
    s = apply_review(s, flashcard(day(10), GOOD), config=NO_FUZZ)
    expected = max(25.0 / (1 + 0.15 * min(k, 4)), 10.0)
    assert s.interval_days == pytest.approx(expected)


def test_error_penalty_without_no_regression_floor() -> None:
    # At n=2 the "no regression" rule does not apply, so the penalty is directly visible.
    intervals = []
    for k in range(7):
        s = make_state(
            repetitions=1,
            interval_days=1.0,
            last_reviewed_at=day(9),
            last_event_outcome=Outcome.SUCCESS,
            recent_errors=tuple(day(5) for _ in range(k)),
        )
        intervals.append(apply_review(s, flashcard(day(10), GOOD), config=NO_FUZZ).interval_days)
    assert intervals == pytest.approx([6 / (1 + 0.15 * min(k, 4)) for k in range(7)])
    assert all(a >= b for a, b in itertools.pairwise(intervals))


def test_old_errors_are_not_penalized() -> None:
    s = make_state(
        repetitions=1,
        interval_days=1.0,
        last_reviewed_at=day(39),
        last_event_outcome=Outcome.SUCCESS,
        recent_errors=(day(5),),  # 35 days before the review
    )
    s = apply_review(s, flashcard(day(40), GOOD), config=NO_FUZZ)
    assert s.interval_days == 6.0
    assert s.recent_errors == ()  # pruned outside the window


# --- A6: relearning steps ---------------------------------------------------------------


def test_relearn_within_window_changes_neither_ef_nor_interval() -> None:
    s = apply_review(_review_state(10.0), flashcard(day(10), AGAIN), config=NO_FUZZ)
    before = s
    s = apply_review(s, flashcard(day(10, minutes=9), AGAIN), config=NO_FUZZ)
    assert (s.easiness, s.interval_days, s.repetitions, s.lapses, s.due_at) == (
        before.easiness,
        before.interval_days,
        before.repetitions,
        before.lapses,
        before.due_at,
    )
    assert s.error_count == before.error_count + 1
    assert len(s.recent_errors) == 2
    assert s.last_reviewed_at == day(10, minutes=9)


def test_review_at_relearn_window_boundary_is_a_normal_review() -> None:
    s = apply_review(_review_state(10.0), flashcard(day(10), AGAIN), config=NO_FUZZ)
    s2 = apply_review(s, flashcard(day(10, minutes=10), AGAIN), config=NO_FUZZ)
    assert s2.lapses == s.lapses + 1
    assert s2.easiness < s.easiness


def test_relearn_only_after_failure() -> None:
    s = apply_review(_review_state(10.0), flashcard(day(10), GOOD), config=NO_FUZZ)
    s2 = apply_review(s, flashcard(day(10, minutes=2), GOOD), config=NO_FUZZ)
    assert s2.repetitions == s.repetitions + 1


# --- A7: cap and floor ------------------------------------------------------------------


def test_interval_cap_365() -> None:
    s = apply_review(_review_state(300.0, ef=2.8), flashcard(day(300), EASY), config=NO_FUZZ)
    assert s.interval_days == 365.0


def test_interval_cap_holds_with_fuzz() -> None:
    for i in range(30):
        s = apply_review(
            _review_state(300.0, ef=2.8),
            flashcard(day(300), EASY),
            config=SrsConfig(),
            fuzz_seed=f"card-{i}",
        )
        assert 365 * 0.95 - 0.01 <= s.interval_days <= 365.0


def test_interval_floor_1_day() -> None:
    s = make_state(recent_errors=(T0, T0, T0, T0))
    s = apply_review(s, flashcard(day(0.1), GOOD), config=NO_FUZZ)
    assert s.interval_days == 1.0


# --- A8: deterministic fuzz -------------------------------------------------------------


def test_fuzz_is_deterministic_and_bounded() -> None:
    values = [deterministic_fuzz(20.0, f"card-{i}:3:0", 0.05, 7.0) for i in range(200)]
    again = [deterministic_fuzz(20.0, f"card-{i}:3:0", 0.05, 7.0) for i in range(200)]
    assert values == again
    assert all(19.0 <= v <= 21.0 for v in values)
    assert min(values) < 20.0 < max(values)
    assert all(round(v, 2) == v for v in values)


def test_fuzz_inactive_below_7_days_and_with_zero_ratio() -> None:
    assert deterministic_fuzz(6.99, "x", 0.05, 7.0) == 6.99
    assert deterministic_fuzz(5.2173913, "x", 0.05, 7.0) == 5.2173913
    assert deterministic_fuzz(20.0, "x", 0.0, 7.0) == 20.0


def test_fuzz_seed_uses_card_repetitions_and_lapses() -> None:
    a = apply_review(_review_state(10.0), flashcard(day(10), GOOD), fuzz_seed="card-a")
    a2 = apply_review(_review_state(10.0), flashcard(day(10), GOOD), fuzz_seed="card-a")
    assert a == a2
    expected = deterministic_fuzz(25.0, "card-a:3:0", 0.05, 7.0)
    assert a.interval_days == expected
    others = {
        apply_review(_review_state(10.0), flashcard(day(10), GOOD), fuzz_seed=f"c{i}").interval_days
        for i in range(20)
    }
    assert len(others) > 1


# --- Monotonicity -----------------------------------------------------------------------


@pytest.mark.parametrize("interval", [1.0, 3.0, 6.0, 10.0, 40.0, 200.0])
@pytest.mark.parametrize("reps", [0, 1, 2, 5])
def test_higher_grade_never_shorter_interval(interval: float, reps: int) -> None:
    base = make_state(
        interval_days=interval,
        repetitions=reps,
        last_reviewed_at=day(0),
        last_event_outcome=Outcome.SUCCESS,
    )
    results = [
        apply_review(base, graded(day(interval), q), fuzz_seed="m").interval_days
        for q in (1, 2, 3, 4, 5)
    ]
    assert results == sorted(results)


# --- Guards -----------------------------------------------------------------------------


def test_out_of_order_review_is_rejected() -> None:
    s = apply_review(None, flashcard(day(5), GOOD))
    with pytest.raises(ValueError, match="replay"):
        apply_review(s, flashcard(day(4), GOOD))


# --- A9: status transitions -------------------------------------------------------------


def _mastered() -> CardState:
    s = _review_state(30.0)
    s = apply_review(s, flashcard(day(30), GOOD), config=NO_FUZZ)
    assert s.status is Status.MASTERED
    return s


def test_mastered_to_review_on_hesitation() -> None:
    s = _mastered()
    assert s.due_at is not None
    s = apply_review(s, flashcard(s.due_at, HARD), config=NO_FUZZ)
    assert s.interval_days >= 21
    assert s.status is Status.REVIEW


def test_mastered_to_learning_on_failure() -> None:
    s = _mastered()
    assert s.due_at is not None
    s = apply_review(s, flashcard(s.due_at, AGAIN), config=NO_FUZZ)
    assert s.status is Status.LEARNING


def test_review_to_learning_on_failure() -> None:
    s = apply_review(_review_state(6.0), flashcard(day(6), AGAIN), config=NO_FUZZ)
    assert s.status is Status.LEARNING


def test_repeated_lapses_make_fragile_and_two_successes_exit() -> None:
    s = apply_review(_review_state(6.0), flashcard(day(6), AGAIN), config=NO_FUZZ)
    assert s.status is Status.LEARNING
    s = apply_review(s, flashcard(day(7), GOOD), config=NO_FUZZ)
    s = apply_review(s, flashcard(day(8), AGAIN), config=NO_FUZZ)
    assert s.lapses == 2
    assert s.status is Status.FRAGILE
    s = apply_review(s, flashcard(day(9), GOOD), config=NO_FUZZ)
    assert s.status is Status.FRAGILE
    s = apply_review(s, flashcard(day(10), GOOD), config=NO_FUZZ)
    assert s.consecutive_successes == 2
    assert s.status is Status.REVIEW


def test_three_recent_errors_make_fragile() -> None:
    s = apply_review(_review_state(6.0), flashcard(day(6), AGAIN), config=NO_FUZZ)
    s = apply_review(s, flashcard(day(6, minutes=2), AGAIN), config=NO_FUZZ)
    assert s.status is Status.LEARNING
    s = apply_review(s, flashcard(day(6, minutes=4), AGAIN), config=NO_FUZZ)
    assert (s.lapses, s.error_count) == (1, 3)
    assert s.status is Status.FRAGILE


def test_old_lapses_do_not_make_fragile() -> None:
    s = make_state(
        repetitions=0,
        lapses=5,
        interval_days=1.0,
        last_reviewed_at=day(0),
        last_event_outcome=Outcome.SUCCESS,
        recent_lapses=(day(0),),
    )
    s = apply_review(s, flashcard(day(70), AGAIN), config=NO_FUZZ)
    assert s.recent_lapses == (day(70),)
    assert s.status is Status.LEARNING


def test_recompute_status_with_later_clock_lets_fragility_expire() -> None:
    s = make_state(
        repetitions=1,
        interval_days=1.0,
        last_reviewed_at=day(1),
        last_event_outcome=Outcome.SUCCESS,
        recent_lapses=(day(0), day(1)),
        status=Status.FRAGILE,
    )
    assert recompute_status(s, day(1)).status is Status.FRAGILE
    assert recompute_status(s, day(62)).status is Status.LEARNING


def test_new_status_until_first_review() -> None:
    s = new_card_state(T0)
    assert recompute_status(s, day(3)).status is Status.NEW


def test_suspended_is_manual_only() -> None:
    s = suspend(apply_review(None, flashcard(day(0), GOOD)))
    assert s.status is Status.SUSPENDED
    s = apply_review(s, flashcard(day(1), GOOD))
    assert s.status is Status.SUSPENDED
    assert s.repetitions == 2  # scheduling continues, status stays suspended
    assert recompute_status(s, day(2)).status is Status.SUSPENDED
    s = unsuspend(s, day(2))
    assert s.status is Status.REVIEW
    assert unsuspend(new_card_state(T0), T0).status is Status.NEW


def test_retention_target_is_consistent_with_math_module() -> None:
    # Sanity: the doc constant S = I / ln(1/0.9) ~= 9.49 I.
    assert 1 / math.log(1 / 0.9) == pytest.approx(9.49, abs=0.01)
