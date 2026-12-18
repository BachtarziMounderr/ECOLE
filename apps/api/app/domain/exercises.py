"""The eight exercise types (§9, DEC-025, REQ-CNT-017): what a `prompt` and an `answer_key`
look like for each type, and a deterministic grader for every type except `free_text`.

Pure: no I/O. Used for authored exercises and to validate AI output (DEC-026: the model never
decides what is correct; this code does)."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Annotated, Any, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    ValidationError,
    model_validator,
)

from app.domain.plain_text import plain_text

BLANK = "___"


class ExerciseSpecError(ValueError):
    """The prompt, answer key or response does not match the exercise type."""

    def __init__(self, message: str, errors: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.errors = errors or []


def _non_empty(value: str) -> str:
    cleaned = plain_text(value)
    if not cleaned:
        raise ValueError("must not be empty")
    return cleaned


Short = Annotated[str, Field(max_length=200), AfterValidator(_non_empty)]
Medium = Annotated[str, Field(max_length=1000), AfterValidator(_non_empty)]
Long = Annotated[str, Field(max_length=4000), AfterValidator(_non_empty)]
CardBack = Annotated[str, Field(max_length=300), AfterValidator(_non_empty)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _unique(values: list[str], label: str) -> None:
    if len({v.casefold() for v in values}) != len(values):
        raise ValueError(f"{label} must be unique")


def _is_permutation(values: list[int], size: int) -> bool:
    return sorted(values) == list(range(size))


# --- prompts and answer keys ---------------------------------------------------------------


class _Key(_Strict):
    explanation: Medium | None = None  # shown after the answer (REQ-P1-003)


class ChoicePrompt(_Strict):
    question: Medium
    options: list[Short] = Field(min_length=3, max_length=5)

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        _unique(self.options, "options")
        return self


class ListeningPrompt(_Strict):
    audio_text: Medium  # read by the browser's speech synthesis (TTS)
    question: Medium | None = None
    options: list[Short] = Field(min_length=3, max_length=5)

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        _unique(self.options, "options")
        return self


class ChoiceKey(_Key):
    correct_index: StrictInt = Field(ge=0)


class FillBlankPrompt(_Strict):
    text: Long
    hint: Short | None = None  # e.g. the base verb to conjugate: "(go)"

    @property
    def blanks(self) -> int:
        return self.text.count(BLANK)

    @model_validator(mode="after")
    def _has_blanks(self) -> Self:
        if not 1 <= self.blanks <= 10:
            raise ValueError(f"text must contain 1 to 10 blanks written {BLANK}")
        return self


class FillBlankKey(_Key):
    answers: list[list[Short]] = Field(min_length=1, max_length=10)
    case_sensitive: StrictBool = False

    @model_validator(mode="after")
    def _alternatives(self) -> Self:
        if any(not 1 <= len(alternatives) <= 10 for alternatives in self.answers):
            raise ValueError("each blank needs 1 to 10 accepted answers")
        return self


class MatchingPrompt(_Strict):
    left: list[Short] = Field(min_length=2, max_length=8)
    right: list[Short] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if len(self.left) != len(self.right):
            raise ValueError("left and right must have the same length")
        _unique(self.left, "left items")
        _unique(self.right, "right items")
        return self


class MatchingKey(_Key):
    # pairs[i] = index in `right` that matches left[i]
    pairs: list[StrictInt]


class OrderingPrompt(_Strict):
    items: list[Short] = Field(min_length=2, max_length=10)


class OrderingKey(_Key):
    # The correct sequence, as indexes into `items`.
    order: list[StrictInt]


class ShortAnswerPrompt(_Strict):
    question: Medium


class ShortAnswerKey(_Key):
    accepted: list[Short] = Field(min_length=1, max_length=10)
    case_sensitive: StrictBool = False


class FreeTextPrompt(_Strict):
    instructions: Long
    min_words: StrictInt = Field(default=0, ge=0, le=500)
    max_words: StrictInt = Field(default=200, ge=1, le=500)

    @model_validator(mode="after")
    def _range(self) -> Self:
        if self.min_words > self.max_words:
            raise ValueError("min_words must not exceed max_words")
        return self


class FreeTextKey(_Key):
    criteria: list[Medium] = Field(min_length=1, max_length=6)
    model_answer: Long | None = None


class FlashcardPrompt(_Strict):
    front: Short


class FlashcardKey(_Key):
    back: CardBack
    example: Medium | None = None


@dataclass(frozen=True)
class _Spec:
    prompt: type[_Strict]
    key: type[_Strict]


SPECS: dict[str, _Spec] = {
    "mcq": _Spec(ChoicePrompt, ChoiceKey),
    "listening_mcq": _Spec(ListeningPrompt, ChoiceKey),
    "fill_blank": _Spec(FillBlankPrompt, FillBlankKey),
    "matching": _Spec(MatchingPrompt, MatchingKey),
    "ordering": _Spec(OrderingPrompt, OrderingKey),
    "short_answer": _Spec(ShortAnswerPrompt, ShortAnswerKey),
    "free_text": _Spec(FreeTextPrompt, FreeTextKey),
    "flashcard": _Spec(FlashcardPrompt, FlashcardKey),
}


def _parse[M: BaseModel](model: type[M], data: Any, where: str) -> M:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        errors = [
            {"loc": [where, *map(str, e["loc"])], "msg": e["msg"]}
            for e in exc.errors(include_url=False, include_context=False, include_input=False)
        ]
        raise ExerciseSpecError(f"invalid {where}", errors) from None


def _cross_check(kind: str, prompt: BaseModel, key: BaseModel) -> None:
    def fail(message: str) -> None:
        raise ExerciseSpecError(message, [{"loc": ["answer_key"], "msg": message}])

    if isinstance(key, ChoiceKey):
        options = prompt.options  # type: ignore[attr-defined]
        if key.correct_index >= len(options):
            fail("correct_index is out of range")
    elif isinstance(prompt, FillBlankPrompt) and isinstance(key, FillBlankKey):
        if len(key.answers) != prompt.blanks:
            fail("one list of accepted answers is required per blank")
    elif isinstance(prompt, MatchingPrompt) and isinstance(key, MatchingKey):
        if not _is_permutation(key.pairs, len(prompt.left)):
            fail("pairs must match every left item to a distinct right item")
    elif (
        isinstance(prompt, OrderingPrompt)
        and isinstance(key, OrderingKey)
        and not _is_permutation(key.order, len(prompt.items))
    ):
        fail("order must be a permutation of the items")


def validate_exercise(
    kind: str, prompt: Any, answer_key: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate and normalize a prompt/answer_key pair. Raises ExerciseSpecError."""
    spec = SPECS.get(kind)
    if spec is None:
        raise ExerciseSpecError("unknown exercise type", [{"loc": ["type"], "msg": "unknown"}])
    parsed_prompt = _parse(spec.prompt, prompt, "prompt")
    parsed_key = _parse(spec.key, answer_key, "answer_key")
    _cross_check(kind, parsed_prompt, parsed_key)
    return (
        parsed_prompt.model_dump(mode="json", exclude_none=True),
        parsed_key.model_dump(mode="json", exclude_none=True),
    )


# --- grading ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Grade:
    ratio: float  # 0.0 to 1.0

    @property
    def correct(self) -> bool:
        return self.ratio >= 1.0


_SPACES = re.compile(r"\s+")
# Typographic apostrophes typed by phones and word processors count as "'".
_APOSTROPHES = str.maketrans(dict.fromkeys("\u2019\u2018\u02bc`", "'"))


def normalize_answer(value: str, *, case_sensitive: bool) -> str:
    text = unicodedata.normalize("NFC", value).translate(_APOSTROPHES)
    text = _SPACES.sub(" ", text).strip().rstrip(".!")
    return text if case_sensitive else text.casefold()


def _matches(given: str, accepted: list[str], case_sensitive: bool) -> bool:
    answer = normalize_answer(given, case_sensitive=case_sensitive)
    return any(answer == normalize_answer(a, case_sensitive=case_sensitive) for a in accepted)


class _ChoiceResponse(_Strict):
    choice: StrictInt


class _AnswersResponse(_Strict):
    answers: list[Annotated[str, Field(max_length=200)]]


class _PairsResponse(_Strict):
    pairs: list[StrictInt]


class _OrderResponse(_Strict):
    order: list[StrictInt]


class _TextResponse(_Strict):
    text: Annotated[str, Field(max_length=4000)]


class _KnownResponse(_Strict):
    known: StrictBool


def _invalid_response() -> ExerciseSpecError:
    return ExerciseSpecError("invalid response", [{"loc": ["response"], "msg": "invalid"}])


def _positions(given: list[int], expected: list[int]) -> float:
    if len(given) != len(expected):
        raise _invalid_response()
    return sum(g == e for g, e in zip(given, expected, strict=True)) / len(expected)


def grade(
    kind: str, prompt: dict[str, Any], answer_key: dict[str, Any], response: Any
) -> Grade | None:
    """Grade a learner response. `None` for free_text (assessed by the AI against the
    criteria, Phase 7). The prompt and key must come from validate_exercise."""
    match kind:
        case "mcq" | "listening_mcq":
            choice = _parse(_ChoiceResponse, response, "response").choice
            if not 0 <= choice < len(prompt["options"]):
                raise _invalid_response()
            return Grade(1.0 if choice == answer_key["correct_index"] else 0.0)
        case "fill_blank":
            answers = _parse(_AnswersResponse, response, "response").answers
            expected: list[list[str]] = answer_key["answers"]
            if len(answers) != len(expected):
                raise _invalid_response()
            case_sensitive = bool(answer_key.get("case_sensitive", False))
            right = sum(
                _matches(given, accepted, case_sensitive)
                for given, accepted in zip(answers, expected, strict=True)
            )
            return Grade(right / len(expected))
        case "matching":
            pairs = _parse(_PairsResponse, response, "response").pairs
            return Grade(_positions(pairs, answer_key["pairs"]))
        case "ordering":
            order = _parse(_OrderResponse, response, "response").order
            return Grade(_positions(order, answer_key["order"]))
        case "short_answer":
            text = _parse(_TextResponse, response, "response").text
            case_sensitive = bool(answer_key.get("case_sensitive", False))
            return Grade(1.0 if _matches(text, answer_key["accepted"], case_sensitive) else 0.0)
        case "flashcard":
            known = _parse(_KnownResponse, response, "response").known
            return Grade(1.0 if known else 0.0)
        case "free_text":
            _parse(_TextResponse, response, "response")
            return None
        case _:
            raise ExerciseSpecError("unknown exercise type")
