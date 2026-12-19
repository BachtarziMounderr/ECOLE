"""Dynamic level adaptation (§21, DEC-012, DEC-021): pure window rules."""

import pytest

from app.domain.leveling import Direction, WindowRules, evaluate_window, lower_level, upper_level

RULES = WindowRules(size=5, up_threshold=90, down_threshold=50, floor=70)


def test_incomplete_window_proposes_nothing() -> None:
    assert evaluate_window([95, 96, 97, 98], "B1", RULES) is None
    assert evaluate_window([10, 20], "B1", RULES) is None


def test_high_results_propose_the_next_level() -> None:
    proposal = evaluate_window([95, 92, 100, 91, 94], "B1", RULES)
    assert proposal is not None
    assert proposal.direction is Direction.UP
    assert proposal.from_level == "B1" and proposal.to_level == "B2"
    assert proposal.window_avg == 94.4


def test_up_needs_an_average_strictly_above_the_threshold() -> None:
    assert evaluate_window([90, 90, 90, 90, 90], "B1", RULES) is None


def test_one_activity_below_the_floor_blocks_the_up_proposal() -> None:
    # Average 92 but one lesson at 69 %: not "regularly" above 90 %.
    assert evaluate_window([100, 100, 100, 100, 69], "B1", RULES) is None
    assert evaluate_window([100, 100, 100, 91, 69], "A2", RULES) is None


def test_only_the_most_recent_window_counts() -> None:
    # Most recent first: the older low score is outside the window of 5.
    proposal = evaluate_window([95, 95, 95, 95, 95, 10, 10], "A2", RULES)
    assert proposal is not None and proposal.direction is Direction.UP


def test_low_results_propose_reinforcing_the_lower_level() -> None:
    proposal = evaluate_window([40, 45, 60, 30, 49], "B1", RULES)
    assert proposal is not None
    assert proposal.direction is Direction.REINFORCE_LOWER
    assert proposal.to_level == "A2"
    assert proposal.window_avg == 44.8


def test_down_needs_an_average_strictly_below_the_threshold() -> None:
    assert evaluate_window([50, 50, 50, 50, 50], "B1", RULES) is None


def test_no_proposal_outside_the_scale() -> None:
    assert evaluate_window([99] * 5, "C2", RULES) is None
    assert evaluate_window([10] * 5, "A1", RULES) is None
    proposal = evaluate_window([99] * 5, "C1", RULES)
    assert proposal is not None and proposal.to_level == "C2"


def test_middle_results_propose_nothing() -> None:
    assert evaluate_window([75, 80, 85, 60, 70], "B1", RULES) is None


def test_settings_drive_the_rules() -> None:
    strict = WindowRules(size=3, up_threshold=95, down_threshold=40, floor=80)
    assert evaluate_window([96, 97, 98], "A1", strict) is not None
    assert evaluate_window([100, 100, 85], "A1", strict) is None  # average 95, not > 95
    assert evaluate_window([45, 50, 40], "B2", strict) is None  # average 45, not < 40
    assert evaluate_window([30, 30, 30], "B2", strict) is not None


def test_scale_neighbours() -> None:
    assert upper_level("A1") == "A2" and upper_level("C2") is None
    assert lower_level("B2") == "B1" and lower_level("A1") is None
    with pytest.raises(ValueError):
        upper_level("Z9")


def test_invalid_rules_are_refused() -> None:
    with pytest.raises(ValueError):
        WindowRules(size=0, up_threshold=90, down_threshold=50, floor=70)
    with pytest.raises(ValueError):
        WindowRules(size=5, up_threshold=40, down_threshold=50, floor=70)
