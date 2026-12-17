"""Tunables of the SRS engine. Defaults equal the ``srs.*`` table of docs/SRS_ALGORITHM.md §4.

The backend builds an ``SrsConfig`` from ``platform_settings`` overrides and passes it to every
call, so a computation is fully determined by its inputs.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from .types import ExerciseType


@dataclass(frozen=True, slots=True)
class TimingThresholds:
    """``t_fast`` / ``t_slow`` in seconds for a deterministic exercise type (section 5.2)."""

    fast_seconds: float
    slow_seconds: float

    def __post_init__(self) -> None:
        if not 0 <= self.fast_seconds <= self.slow_seconds:
            raise ValueError("timing thresholds must satisfy 0 <= fast <= slow")


DEFAULT_TIMING: Mapping[ExerciseType, TimingThresholds] = MappingProxyType(
    {
        ExerciseType.MCQ: TimingThresholds(6, 15),
        ExerciseType.LISTENING_MCQ: TimingThresholds(10, 25),
        ExerciseType.FILL_BLANK: TimingThresholds(10, 25),
        ExerciseType.SHORT_ANSWER: TimingThresholds(12, 30),
        ExerciseType.MATCHING: TimingThresholds(20, 45),
        ExerciseType.ORDERING: TimingThresholds(15, 40),
    }
)


def _default_timing() -> Mapping[ExerciseType, TimingThresholds]:
    return DEFAULT_TIMING


@dataclass(frozen=True, slots=True)
class SrsConfig:
    """Frozen SRS parameters (``SrsParams`` in the doc)."""

    # Easiness factor (A2)
    initial_ef: float = 2.5
    min_ef: float = 1.3
    max_ef: float = 2.8
    difficulty_ef_step: float = 0.15
    reference_difficulty: int = 3
    # Intervals (SM-2, A5, A7)
    first_interval_days: float = 1.0
    second_interval_days: float = 6.0
    hesitation_second_interval_days: float = 3.0
    min_interval_days: float = 1.0
    max_interval_days: float = 365.0
    hesitation_factor: float = 0.8
    easy_bonus: float = 1.15
    late_review_credit: float = 0.5  # A4
    # Error-frequency penalty (A3)
    error_window_days: float = 30.0
    error_penalty_per_error: float = 0.15
    error_penalty_cap: int = 4
    # Relearning steps (A6)
    relearn_window_minutes: float = 10.0
    # Deterministic fuzz (A8)
    fuzz_ratio: float = 0.05
    fuzz_min_interval_days: float = 7.0
    # Statuses (A9)
    mastered_min_interval_days: float = 21.0
    fragile_lapses: int = 2
    fragile_lapse_window_days: float = 60.0
    fragile_recent_errors: int = 3
    fragile_exit_successes: int = 2
    # Daily queue (section 11), per language
    daily_new_limit: int = 10
    daily_review_limit: int = 100
    new_interleave_every: int = 4
    # Retention curve (section 9)
    target_retention: float = 0.9
    # Grade derivation (section 5.2)
    max_response_time_ms: int = 600_000
    timing: Mapping[ExerciseType, TimingThresholds] = field(default_factory=_default_timing)

    def __post_init__(self) -> None:
        checks = [
            (0 < self.min_ef <= self.max_ef, "0 < min_ef <= max_ef"),
            (
                0 < self.min_interval_days <= self.max_interval_days,
                "0 < min_interval_days <= max_interval_days",
            ),
            (0 <= self.fuzz_ratio < 1, "0 <= fuzz_ratio < 1"),
            (0 < self.target_retention < 1, "0 < target_retention < 1"),
            (self.error_penalty_per_error >= 0, "error_penalty_per_error >= 0"),
            (self.error_penalty_cap >= 0, "error_penalty_cap >= 0"),
            (self.daily_new_limit >= 0, "daily_new_limit >= 0"),
            (self.daily_review_limit >= 0, "daily_review_limit >= 0"),
            (self.new_interleave_every >= 1, "new_interleave_every >= 1"),
            (self.relearn_window_minutes >= 0, "relearn_window_minutes >= 0"),
        ]
        for ok, rule in checks:
            if not ok:
                raise ValueError(f"invalid SrsConfig: {rule}")


DEFAULT_CONFIG = SrsConfig()
