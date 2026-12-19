"""Dynamic level adaptation (§21, DEC-012, DEC-021). Pure: no I/O, no clock.

A path (Parcours 1 lessons, Parcours 2 conversations) is evaluated on its own window of the
most recent scored activities. The rules only *propose*: the level changes when the learner
accepts (REQ-LVL-006), and "reinforce the lower level" does not lower it unless the learner
explicitly asks to (DEC-012).
"""

import enum
from collections.abc import Sequence
from dataclasses import dataclass

CEFR_SCALE = ("A1", "A2", "B1", "B2", "C1", "C2")


class Direction(enum.StrEnum):
    UP = "up"
    REINFORCE_LOWER = "reinforce_lower"


@dataclass(frozen=True)
class WindowRules:
    """From platform_settings: window size, `level_up_threshold`, `level_down_threshold`, and
    the floor no activity of an "up" window may fall under (`lesson_pass_threshold`)."""

    size: int
    up_threshold: float
    down_threshold: float
    floor: float

    def __post_init__(self) -> None:
        if self.size < 1:
            raise ValueError("window size must be at least 1")
        if not 0 <= self.down_threshold < self.up_threshold <= 100:
            raise ValueError("thresholds must satisfy 0 <= down < up <= 100")


@dataclass(frozen=True)
class LevelProposalDraft:
    direction: Direction
    from_level: str
    to_level: str
    window_avg: float


def _index(level: str) -> int:
    try:
        return CEFR_SCALE.index(level)
    except ValueError as exc:
        raise ValueError(f"unknown CEFR level: {level}") from exc


def upper_level(level: str) -> str | None:
    i = _index(level)
    return CEFR_SCALE[i + 1] if i + 1 < len(CEFR_SCALE) else None


def lower_level(level: str) -> str | None:
    i = _index(level)
    return CEFR_SCALE[i - 1] if i > 0 else None


def evaluate_window(
    scores_recent_first: Sequence[float], level: str, rules: WindowRules
) -> LevelProposalDraft | None:
    """DEC-021: nothing until the window is complete; "up" when the average is above the up
    threshold and no activity is under the floor; "reinforce lower" when the average is under
    the down threshold. The caller passes only the activities that count (after the last
    decision, so a declined proposal is not made again before the window is renewed)."""
    if len(scores_recent_first) < rules.size:
        return None
    window = [float(s) for s in scores_recent_first[: rules.size]]
    avg = round(sum(window) / len(window), 1)
    if avg > rules.up_threshold and min(window) >= rules.floor:
        target = upper_level(level)
        if target is None:
            return None
        return LevelProposalDraft(Direction.UP, level, target, avg)
    if avg < rules.down_threshold:
        target = lower_level(level)
        if target is None:
            return None
        return LevelProposalDraft(Direction.REINFORCE_LOWER, level, target, avg)
    return None
