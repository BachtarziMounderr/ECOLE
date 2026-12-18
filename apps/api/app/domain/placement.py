"""Adaptive placement test (§19, §20, DEC-027). Pure: no I/O.

The test starts at A2 with a block of items of that level. A block at or above the `up`
threshold moves one level up, below `down` one level down; in between, the level is found.
A level already tested is never tested again: moving up onto a failed level, or down onto a
passed one, brackets the result. A1 and C1 are the ends (C2 is not placed by the test)."""

from dataclasses import dataclass

LEVELS = ("A1", "A2", "B1", "B2", "C1")
START = "A2"
BLOCK_SIZE = 5


@dataclass(frozen=True)
class Step:
    """After a block: either the next level to test, or the result."""

    next_level: str | None
    result: str | None


def after_block(
    results: dict[str, float], level: str, ratio: float, *, up: float, down: float
) -> Step:
    """`results` holds the ratio (0..1) of the levels already tested, without `level`.
    `up` and `down` are ratios (0.7 and 0.5 by default)."""
    if level not in LEVELS:
        raise ValueError(f"unknown level {level}")
    if not 0 <= down <= up <= 1:
        raise ValueError("thresholds must satisfy 0 <= down <= up <= 1")
    index = LEVELS.index(level)
    if ratio >= up:
        if index == len(LEVELS) - 1:
            return Step(None, level)
        higher = LEVELS[index + 1]
        return Step(None, level) if higher in results else Step(higher, None)
    if ratio < down:
        if index == 0:
            return Step(None, level)
        lower = LEVELS[index - 1]
        return Step(None, lower) if lower in results else Step(lower, None)
    return Step(None, level)


def max_items() -> int:
    """Each level is tested at most once: 25 items at most (DEC-027 allows 30)."""
    return BLOCK_SIZE * len(LEVELS)
