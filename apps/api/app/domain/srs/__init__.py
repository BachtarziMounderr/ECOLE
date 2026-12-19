"""Pure, deterministic spaced-repetition engine (adapted SM-2). See docs/SRS_ALGORITHM.md.

No I/O, no ORM, no clock reads: every instant is passed in as a timezone-aware datetime and
every tunable comes from ``SrsConfig``.
"""

from .config import DEFAULT_CONFIG, DEFAULT_TIMING, SrsConfig, TimingThresholds
from .grading import derive_grade, outcome_for_grade, worst_conversation_signal
from .queue import DailyQueue, QueueCandidate, QueueLimits, build_daily_queue
from .retention import (
    TRACKED_STATUSES,
    RetentionPoint,
    average_retention,
    average_retention_curve,
    planned_retention_curve,
    retention,
    retention_curve,
    sawtooth_curve,
    stability_days,
)
from .scheduler import (
    apply_review,
    deterministic_fuzz,
    effective_base,
    new_card_state,
    recompute_status,
    replay,
    replay_history,
    suspend,
    unsuspend,
)
from .types import (
    CardState,
    ExerciseType,
    NotionSignal,
    Outcome,
    ReviewInput,
    ReviewSource,
    SelfRating,
    Status,
)

__all__ = [
    "DEFAULT_CONFIG",
    "DEFAULT_TIMING",
    "TRACKED_STATUSES",
    "CardState",
    "DailyQueue",
    "ExerciseType",
    "NotionSignal",
    "Outcome",
    "QueueCandidate",
    "QueueLimits",
    "RetentionPoint",
    "ReviewInput",
    "ReviewSource",
    "SelfRating",
    "SrsConfig",
    "Status",
    "TimingThresholds",
    "apply_review",
    "average_retention",
    "average_retention_curve",
    "build_daily_queue",
    "derive_grade",
    "deterministic_fuzz",
    "effective_base",
    "new_card_state",
    "outcome_for_grade",
    "planned_retention_curve",
    "recompute_status",
    "replay",
    "replay_history",
    "retention",
    "retention_curve",
    "sawtooth_curve",
    "stability_days",
    "suspend",
    "unsuspend",
    "worst_conversation_signal",
]
