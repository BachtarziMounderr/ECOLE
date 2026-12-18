"""How an exercise is shown to a learner and how their answer is read back (DEC-069, KI-019).

Matching columns and ordering items are shuffled every time they are served, and the learner
answers with the TEXT of the items, never with positions. The stored prompt therefore reveals
nothing about the expected order, and the server needs no memory of what it showed.

Pure: no I/O; the random generator is injected (tests use a seeded one)."""

import random
from typing import Annotated, Any

from pydantic import Field

from app.domain.exercises import (
    ExerciseSpecError,
    Grade,
    _parse,
    _Strict,
    grade,
    normalize_answer,
)

Item = Annotated[str, Field(max_length=200)]


def present(kind: str, prompt: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    """The prompt as served to a learner: same content, item order shuffled where it matters."""
    if kind == "matching":
        left, right = list(prompt["left"]), list(prompt["right"])
        rng.shuffle(left)
        rng.shuffle(right)
        return {**prompt, "left": left, "right": right}
    if kind == "ordering":
        items = list(prompt["items"])
        rng.shuffle(items)
        return {**prompt, "items": items}
    return dict(prompt)


class _MatchesResponse(_Strict):
    pairs: list[tuple[Item, Item]] = Field(max_length=10)


class _SequenceResponse(_Strict):
    sequence: list[Item] = Field(max_length=10)


def _invalid() -> ExerciseSpecError:
    return ExerciseSpecError("invalid response", [{"loc": ["response"], "msg": "invalid"}])


def _same(a: str, b: str) -> bool:
    return normalize_answer(a, case_sensitive=True) == normalize_answer(b, case_sensitive=True)


def grade_learner(
    kind: str, prompt: dict[str, Any], answer_key: dict[str, Any], response: Any
) -> Grade | None:
    """Grade a learner's response. Matching: `{"pairs": [[left, right], ...]}`, one pair per
    left item; ordering: `{"sequence": [item, ...]}`, every item once. Other types use the
    response format of `exercises.grade`. `None` = free text, assessed by the AI."""
    if kind == "matching":
        given = _parse(_MatchesResponse, response, "response").pairs
        left, right = prompt["left"], prompt["right"]
        if len(given) != len(left):
            raise _invalid()
        chosen: dict[int, str] = {}
        for left_text, right_text in given:
            index = next((i for i, text in enumerate(left) if _same(text, left_text)), None)
            if index is None or index in chosen:
                raise _invalid()
            if not any(_same(text, right_text) for text in right):
                raise _invalid()
            chosen[index] = right_text
        right_ok = sum(_same(chosen[i], right[answer_key["pairs"][i]]) for i in range(len(left)))
        return Grade(right_ok / len(left))
    if kind == "ordering":
        sequence = _parse(_SequenceResponse, response, "response").sequence
        items = prompt["items"]
        normalized = sorted(normalize_answer(t, case_sensitive=True) for t in sequence)
        if normalized != sorted(normalize_answer(t, case_sensitive=True) for t in items):
            raise _invalid()  # every item exactly once
        expected = [items[i] for i in answer_key["order"]]
        return Grade(sum(_same(g, e) for g, e in zip(sequence, expected, strict=True)) / len(items))
    return grade(kind, prompt, answer_key, response)


def correct_answer(kind: str, prompt: dict[str, Any], answer_key: dict[str, Any]) -> dict[str, Any]:
    """The expected answer in readable form, shown after a practice answer."""
    match kind:
        case "mcq" | "listening_mcq":
            index = answer_key["correct_index"]
            return {"choice": index, "text": prompt["options"][index]}
        case "fill_blank":
            return {"answers": [alternatives[0] for alternatives in answer_key["answers"]]}
        case "matching":
            return {
                "pairs": [
                    [left, prompt["right"][answer_key["pairs"][i]]]
                    for i, left in enumerate(prompt["left"])
                ]
            }
        case "ordering":
            return {"sequence": [prompt["items"][i] for i in answer_key["order"]]}
        case "short_answer":
            return {"accepted": list(answer_key["accepted"])}
        case "flashcard":
            return {"back": answer_key["back"], "example": answer_key.get("example")}
        case "free_text":
            return {
                "criteria": list(answer_key["criteria"]),
                "model_answer": answer_key.get("model_answer"),
            }
        case _:
            raise ExerciseSpecError("unknown exercise type")


def score_percent(results: list[tuple[float, int]]) -> float:
    """Weighted score in percent from (ratio, points) pairs, rounded to 2 decimals."""
    total = sum(points for _, points in results)
    if total <= 0:
        return 0.0
    return round(100 * sum(ratio * points for ratio, points in results) / total, 2)
