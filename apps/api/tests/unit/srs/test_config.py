"""SrsConfig defaults must match the srs.* table of docs/SRS_ALGORITHM.md (section 4)."""

import pytest

from app.domain.srs import ExerciseType, SrsConfig, TimingThresholds


def test_defaults_match_documented_platform_settings() -> None:
    c = SrsConfig()
    assert c.initial_ef == 2.5
    assert (c.min_ef, c.max_ef) == (1.3, 2.8)
    assert c.max_interval_days == 365
    assert c.min_interval_days == 1
    assert c.hesitation_factor == 0.8
    assert c.easy_bonus == 1.15
    assert c.error_window_days == 30
    assert c.error_penalty_per_error == 0.15
    assert c.error_penalty_cap == 4
    assert c.relearn_window_minutes == 10
    assert c.fuzz_ratio == 0.05
    assert c.fuzz_min_interval_days == 7
    assert c.mastered_min_interval_days == 21
    assert c.fragile_lapses == 2
    assert c.fragile_lapse_window_days == 60
    assert c.fragile_recent_errors == 3
    assert c.fragile_exit_successes == 2
    assert c.daily_new_limit == 10
    assert c.daily_review_limit == 100
    assert c.new_interleave_every == 4
    assert c.target_retention == 0.9
    assert c.max_response_time_ms == 600_000


def test_default_timing_thresholds_match_doc() -> None:
    t = SrsConfig().timing
    assert t[ExerciseType.MCQ] == TimingThresholds(6, 15)
    assert t[ExerciseType.LISTENING_MCQ] == TimingThresholds(10, 25)
    assert t[ExerciseType.FILL_BLANK] == TimingThresholds(10, 25)
    assert t[ExerciseType.SHORT_ANSWER] == TimingThresholds(12, 30)
    assert t[ExerciseType.MATCHING] == TimingThresholds(20, 45)
    assert t[ExerciseType.ORDERING] == TimingThresholds(15, 40)


def test_config_is_frozen() -> None:
    c = SrsConfig()
    with pytest.raises(AttributeError):
        c.min_ef = 1.0  # type: ignore[misc]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_ef": 3.0, "max_ef": 2.0},
        {"min_ef": 0.0},
        {"min_interval_days": 0.0},
        {"max_interval_days": 0.5},
        {"fuzz_ratio": -0.1},
        {"fuzz_ratio": 1.0},
        {"target_retention": 1.0},
        {"target_retention": 0.0},
        {"error_penalty_per_error": -1.0},
        {"error_penalty_cap": -1},
        {"daily_new_limit": -1},
        {"daily_review_limit": -1},
        {"new_interleave_every": 0},
        {"relearn_window_minutes": -1.0},
    ],
)
def test_invalid_config_is_rejected(kwargs: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        SrsConfig(**kwargs)  # type: ignore[arg-type]


def test_timing_thresholds_validation() -> None:
    with pytest.raises(ValueError):
        TimingThresholds(10, 5)
    with pytest.raises(ValueError):
        TimingThresholds(-1, 5)
