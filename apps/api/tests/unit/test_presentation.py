"""Shuffled presentation and text-based answers (DEC-069, KI-019)."""

import random

import pytest

from app.domain.exercises import ExerciseSpecError
from app.domain.presentation import correct_answer, grade_learner, present, score_percent

MATCHING = {"left": ["go", "see", "eat"], "right": ["went", "saw", "ate"]}
MATCHING_KEY = {"pairs": [0, 1, 2]}
ORDERING = {"items": ["yesterday", "I", "went", "home"]}
ORDERING_KEY = {"order": [1, 2, 3, 0]}  # "I went home yesterday"


def rng(seed: int) -> random.Random:
    return random.Random(seed)  # noqa: S311 - reproducible shuffles, not security


def test_presentation_keeps_the_content_and_varies_the_order() -> None:
    orders = {tuple(present("ordering", ORDERING, rng(seed))["items"]) for seed in range(20)}
    assert len(orders) > 1
    assert all(sorted(o) == sorted(ORDERING["items"]) for o in orders)
    shown = present("matching", MATCHING, rng(3))
    assert sorted(shown["left"]) == sorted(MATCHING["left"])
    assert sorted(shown["right"]) == sorted(MATCHING["right"])
    assert present("mcq", {"question": "q", "options": ["a", "b", "c"]}, rng(1)) == {
        "question": "q",
        "options": ["a", "b", "c"],
    }


def test_matching_is_graded_by_text_whatever_the_order_shown() -> None:
    right = {"pairs": [["eat", "ate"], ["go", "went"], ["see", "saw"]]}
    assert grade_learner("matching", MATCHING, MATCHING_KEY, right).ratio == 1.0
    one_wrong = {"pairs": [["eat", "saw"], ["go", "went"], ["see", "ate"]]}
    assert grade_learner("matching", MATCHING, MATCHING_KEY, one_wrong).ratio == pytest.approx(
        1 / 3
    )


@pytest.mark.parametrize(
    "response",
    [
        {"pairs": [["go", "went"], ["go", "saw"], ["eat", "ate"]]},  # left twice
        {"pairs": [["go", "went"], ["see", "saw"]]},  # missing one
        {"pairs": [["go", "gone"], ["see", "saw"], ["eat", "ate"]]},  # unknown right item
        {"pairs": [[0, 1]]},  # positions are not accepted
    ],
)
def test_invalid_matching_responses_are_rejected(response: object) -> None:
    with pytest.raises(ExerciseSpecError):
        grade_learner("matching", MATCHING, MATCHING_KEY, response)


def test_ordering_is_graded_by_text() -> None:
    good = {"sequence": ["I", "went", "home", "yesterday"]}
    assert grade_learner("ordering", ORDERING, ORDERING_KEY, good).correct
    half = {"sequence": ["I", "went", "yesterday", "home"]}
    assert grade_learner("ordering", ORDERING, ORDERING_KEY, half).ratio == 0.5
    with pytest.raises(ExerciseSpecError):
        grade_learner("ordering", ORDERING, ORDERING_KEY, {"sequence": ["I", "went", "home"]})
    with pytest.raises(ExerciseSpecError):
        grade_learner("ordering", ORDERING, ORDERING_KEY, {"order": [1, 2, 3, 0]})


def test_ordering_with_repeated_words() -> None:
    prompt = {"items": ["the", "cat", "saw", "the", "dog"]}
    key = {"order": [0, 1, 2, 3, 4]}
    response = {"sequence": ["the", "cat", "saw", "the", "dog"]}
    assert grade_learner("ordering", prompt, key, response).correct


def test_other_types_use_the_standard_grader() -> None:
    prompt = {"question": "Past of go?", "options": ["goed", "went", "gone"]}
    assert grade_learner("mcq", prompt, {"correct_index": 1}, {"choice": 1}).correct
    assert (
        grade_learner("free_text", {"instructions": "x"}, {"criteria": ["c"]}, {"text": "t"})
        is None
    )


def test_correct_answers_are_readable() -> None:
    assert correct_answer("ordering", ORDERING, ORDERING_KEY) == {
        "sequence": ["I", "went", "home", "yesterday"]
    }
    assert correct_answer("matching", MATCHING, MATCHING_KEY)["pairs"][0] == ["go", "went"]
    assert correct_answer("mcq", {"options": ["a", "b", "c"]}, {"correct_index": 2}) == {
        "choice": 2,
        "text": "c",
    }
    assert correct_answer("fill_blank", {"text": "I ___"}, {"answers": [["went", "go"]]}) == {
        "answers": ["went"]
    }


def test_weighted_score() -> None:
    assert score_percent([(1.0, 1), (0.0, 1), (1.0, 2)]) == 75.0
    assert score_percent([(0.5, 1), (1.0, 2)]) == pytest.approx(83.33)
    assert score_percent([]) == 0.0
