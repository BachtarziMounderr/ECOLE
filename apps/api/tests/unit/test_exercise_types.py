"""Exercise types (REQ-CNT-017, DEC-025): prompt/answer_key validation and deterministic grading."""

from typing import Any

import pytest

from app.domain.exercises import (
    ExerciseSpecError,
    grade,
    validate_exercise,
)
from app.domain.plain_text import plain_text

VALID: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "mcq": (
        {"question": "Choose the past of 'go'", "options": ["goed", "went", "gone"]},
        {"correct_index": 1, "explanation": "Irregular verb."},
    ),
    "listening_mcq": (
        {"audio_text": "I live in Oran.", "options": ["Oran", "Alger", "Annaba"]},
        {"correct_index": 0},
    ),
    "fill_blank": (
        {"text": "She ___ to school every day and ___ home at five."},
        {"answers": [["goes", "walks"], ["comes"]]},
    ),
    "matching": (
        {"left": ["dog", "cat", "bird"], "right": ["chat", "oiseau", "chien"]},
        {"pairs": [2, 0, 1]},
    ),
    "ordering": ({"items": ["I", "am", "happy"]}, {"order": [0, 1, 2]}),
    "short_answer": (
        {"question": "Translate: merci"},
        {"accepted": ["thank you", "thanks"]},
    ),
    "free_text": (
        {"instructions": "Describe your town.", "min_words": 30, "max_words": 120},
        {"criteria": ["Uses the present simple", "Mentions two places"]},
    ),
    "flashcard": ({"front": "der Hund"}, {"back": "le chien", "example": "Der Hund bellt."}),
}


@pytest.mark.parametrize("kind", sorted(VALID))
def test_every_type_accepts_a_valid_pair(kind: str) -> None:
    prompt, key = VALID[kind]
    normalized_prompt, normalized_key = validate_exercise(kind, prompt, key)
    assert isinstance(normalized_prompt, dict)
    assert isinstance(normalized_key, dict)


@pytest.mark.parametrize(
    ("kind", "prompt", "key"),
    [
        ("mcq", {"question": "q", "options": ["a", "b"]}, {"correct_index": 0}),  # < 3 options
        ("mcq", {"question": "q", "options": ["a", "a", "b"]}, {"correct_index": 0}),  # duplicate
        ("mcq", {"question": "q", "options": ["a", "b", "c"]}, {"correct_index": 3}),  # range
        ("listening_mcq", {"audio_text": "", "options": ["a", "b", "c"]}, {"correct_index": 0}),
        ("fill_blank", {"text": "no blank here"}, {"answers": [["x"]]}),
        ("fill_blank", {"text": "one ___ blank"}, {"answers": [["x"], ["y"]]}),  # count
        ("fill_blank", {"text": "one ___ blank"}, {"answers": [[]]}),
        ("matching", {"left": ["a", "b"], "right": ["x"]}, {"pairs": [0, 0]}),
        ("matching", {"left": ["a", "b"], "right": ["x", "y"]}, {"pairs": [0, 0]}),  # bijection
        ("ordering", {"items": ["a", "b", "c"]}, {"order": [0, 1, 1]}),
        ("ordering", {"items": ["a"]}, {"order": [0]}),
        ("short_answer", {"question": "q"}, {"accepted": []}),
        ("free_text", {"instructions": "i", "min_words": 50, "max_words": 10}, {"criteria": ["c"]}),
        ("free_text", {"instructions": "i"}, {"criteria": []}),
        ("flashcard", {"front": "x"}, {}),
        ("mcq", {"question": "q", "options": ["a", "b", "c"], "extra": 1}, {"correct_index": 0}),
        ("unknown", {}, {}),
    ],
)
def test_invalid_pairs_are_rejected(kind: str, prompt: dict[str, Any], key: dict[str, Any]) -> None:
    with pytest.raises(ExerciseSpecError):
        validate_exercise(kind, prompt, key)


def test_markup_is_stripped_from_every_text_field() -> None:
    prompt, key = validate_exercise(
        "mcq",
        {"question": "<script>alert(1)</script>Pick <b>one</b>", "options": ["a", "b", "c"]},
        {"correct_index": 0, "explanation": "<img src=x onerror=alert(1)>Because"},
    )
    assert prompt["question"] == "Pick one"
    assert key["explanation"] == "Because"


def test_plain_text_keeps_comparisons_and_line_breaks() -> None:
    assert plain_text("2 < 3 and 5 > 4\r\nnext\x00") == "2 < 3 and 5 > 4\nnext"
    assert plain_text("<style>p{}</style><p>Hi</p>") == "Hi"


def test_a_field_that_is_only_markup_is_empty_and_rejected() -> None:
    with pytest.raises(ExerciseSpecError):
        validate_exercise("short_answer", {"question": "<script>x</script>"}, {"accepted": ["a"]})


# --- grading ------------------------------------------------------------------------------


def _grade(kind: str, response: dict[str, Any]) -> float | None:
    prompt, key = validate_exercise(kind, *VALID[kind])
    result = grade(kind, prompt, key, response)
    return None if result is None else result.ratio


def test_mcq_grading() -> None:
    assert _grade("mcq", {"choice": 1}) == 1.0
    assert _grade("mcq", {"choice": 0}) == 0.0
    assert _grade("listening_mcq", {"choice": 0}) == 1.0


def test_fill_blank_grading_is_per_blank_and_tolerant_to_case_and_spacing() -> None:
    assert _grade("fill_blank", {"answers": ["  WALKS ", "comes"]}) == 1.0
    assert _grade("fill_blank", {"answers": ["goes", "went"]}) == 0.5


def test_case_sensitive_answers() -> None:
    prompt, key = validate_exercise(
        "short_answer",
        {"question": "Noun for dog?"},
        {"accepted": ["Hund"], "case_sensitive": True},
    )
    assert grade("short_answer", prompt, key, {"text": "Hund"}).ratio == 1.0  # type: ignore[union-attr]
    assert grade("short_answer", prompt, key, {"text": "hund"}).ratio == 0.0  # type: ignore[union-attr]


def test_apostrophes_are_normalized() -> None:
    prompt, key = validate_exercise(
        "short_answer", {"question": "Contract: I am"}, {"accepted": ["I'm"]}
    )
    assert grade("short_answer", prompt, key, {"text": "I\u2019m"}).ratio == 1.0  # type: ignore[union-attr]


def test_matching_and_ordering_grade_partially() -> None:
    assert _grade("matching", {"pairs": [2, 0, 1]}) == 1.0
    assert _grade("matching", {"pairs": [2, 1, 0]}) == pytest.approx(1 / 3)
    assert _grade("ordering", {"order": [0, 1, 2]}) == 1.0
    assert _grade("ordering", {"order": [1, 0, 2]}) == pytest.approx(1 / 3)


def test_short_answer_and_flashcard() -> None:
    assert _grade("short_answer", {"text": "Thanks"}) == 1.0
    assert _grade("short_answer", {"text": "merci"}) == 0.0
    assert _grade("flashcard", {"known": True}) == 1.0
    assert _grade("flashcard", {"known": False}) == 0.0


def test_free_text_has_no_deterministic_grader() -> None:
    assert _grade("free_text", {"text": "My town is nice."}) is None


@pytest.mark.parametrize(
    ("kind", "response"),
    [
        ("mcq", {"choice": 7}),
        ("mcq", {"choice": "1"}),
        ("fill_blank", {"answers": ["only one"]}),
        ("matching", {"pairs": [0, 1]}),
        ("ordering", {"order": [0, 1, 2, 3]}),
        ("short_answer", {}),
    ],
)
def test_malformed_responses_are_rejected(kind: str, response: dict[str, Any]) -> None:
    prompt, key = validate_exercise(kind, *VALID[kind])
    with pytest.raises(ExerciseSpecError):
        grade(kind, prompt, key, response)
