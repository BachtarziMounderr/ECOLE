"""Adaptive placement rule (DEC-027) and the item bank."""

import pytest

from app.domain.exercises import validate_exercise
from app.domain.placement import BLOCK_SIZE, LEVELS, START, after_block, max_items
from app.modules.learning.placement_bank import BANK, items_for

UP, DOWN = 0.7, 0.5


def run(ratios: dict[str, float]) -> tuple[list[str], str]:
    """Simulate a learner who scores `ratios[level]` at each level; returns path and result."""
    level, results, path = "A2", {}, []
    while True:
        path.append(level)
        step = after_block(results, level, ratios[level], up=UP, down=DOWN)
        results[level] = ratios[level]
        if step.result is not None:
            return path, step.result
        assert step.next_level is not None
        level = step.next_level


@pytest.mark.parametrize(
    ("ratios", "path", "result"),
    [
        ({"A1": 0.2, "A2": 0.2}, ["A2", "A1"], "A1"),  # complete beginner
        ({"A1": 1.0, "A2": 0.4}, ["A2", "A1"], "A1"),  # bracketed: A1 passed, A2 failed
        ({"A2": 0.6}, ["A2"], "A2"),  # between the thresholds
        ({"A2": 0.8, "B1": 0.4}, ["A2", "B1"], "A2"),  # moving down onto a passed level
        ({"A2": 0.8, "B1": 0.8, "B2": 0.6}, ["A2", "B1", "B2"], "B2"),
        ({"A2": 1, "B1": 1, "B2": 1, "C1": 1}, ["A2", "B1", "B2", "C1"], "C1"),  # top
        ({"A2": 1, "B1": 1, "B2": 1, "C1": 0.2}, ["A2", "B1", "B2", "C1"], "B2"),
    ],
)
def test_paths(ratios: dict[str, float], path: list[str], result: str) -> None:
    assert run(ratios) == (path, result)


def test_thresholds_are_inclusive_upwards() -> None:
    assert after_block({}, "A2", 0.7, up=UP, down=DOWN).next_level == "B1"
    assert after_block({}, "A2", 0.5, up=UP, down=DOWN).result == "A2"
    assert after_block({}, "A2", 0.49, up=UP, down=DOWN).next_level == "A1"


def test_never_more_than_thirty_items() -> None:
    assert max_items() <= 30


def test_invalid_input_is_refused() -> None:
    with pytest.raises(ValueError):
        after_block({}, "C2", 1, up=UP, down=DOWN)
    with pytest.raises(ValueError):
        after_block({}, "A2", 1, up=0.4, down=0.5)


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_bank_has_a_full_valid_block_per_level(language: str) -> None:
    for level in LEVELS:
        items = items_for(language, level)
        assert len(items) >= BLOCK_SIZE, (language, level)
        for item in items:
            validate_exercise(item.type, item.prompt, item.answer_key)
    keys = [item.key for item in BANK]
    assert len(keys) == len(set(keys))


@pytest.mark.parametrize("language", ["en", "de"])
def test_each_block_mixes_skills(language: str) -> None:
    for level in LEVELS:
        assert len({item.skill for item in items_for(language, level)}) >= 2


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_first_block_alone_covers_four_skills(language: str) -> None:
    """A test may stop after the first block (§19): it still covers at least four skills."""
    assert len({item.skill for item in items_for(language, START)}) >= 4
