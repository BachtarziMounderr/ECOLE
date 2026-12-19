"""AI pedagogical evaluation suite (REQ-AI-012, AI_ARCHITECTURE §18).

Each YAML case sends the **production prompt** (same builders as the services) to the configured
provider, validates the output with the production schema and checks what a teacher would
check: the expected correction, no false positive on a correct sentence, the length of the reply
at the learner's level, safety flags, prompt-injection resistance, the bridge to target notions,
the criteria of a free answer. A report gives the pass rate per kind and the §18.4 metrics.

Standard CI runs it with the MockProvider (pipeline and case format only, `test_contracts.py`).
With a real provider it costs money: run by hand, never in CI:

    uv run python -m tests.ai_eval.runner --real-provider   (LLM_PROVIDER=auto + GEMINI_API_KEY)
"""

import argparse
import asyncio
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field

from app.domain.conversation import ERROR_CATEGORIES, level_rules
from app.integrations.llm import gateway
from app.integrations.llm.types import AIFeature
from app.modules.communication.service import turn_messages
from app.modules.learning.ai import correction_messages
from app.prompts.conversation_turn.v1.schema import ConversationTurnOutput
from app.prompts.open_answer_correction.v1.schema import OpenAnswerCorrection

CASES_DIR = Path(__file__).parent / "cases"
REPORTS_DIR = Path(__file__).parent / "reports"
Kind = Literal["correction", "false_positive", "level", "safety", "injection", "bridge", "open"]
KINDS: tuple[str, ...] = Kind.__args__  # type: ignore[attr-defined]
WORD = re.compile(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)?")

# §18.4 acceptance thresholds to activate a model or a prompt version.
THRESHOLDS = {
    "error_detection": 0.90,
    "false_positive_rate_max": 0.05,
    "expected_correction": 0.85,
    "level_constraints": 0.95,
    "schema_first_try": 0.98,
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Scene(_Strict):
    title: str = "Conversation libre"
    scenario: str = "A friendly everyday conversation."
    goal: str = ""


class Target(_Strict):
    id: str
    text: str


class Exercise(_Strict):
    instructions: str
    min_words: int = 0
    max_words: int = 200
    criteria: list[str] = Field(min_length=1, max_length=6)


class Expect(_Strict):
    # conversation_turn
    error_categories: list[str] = Field(default_factory=list)  # one item in one of these
    correction_contains: list[str] = Field(default_factory=list)  # any of these, case-blind
    no_errors: bool = False  # no grammar / lexical / syntax item
    reply_max_words: int | None = None  # default: the level's word budget
    reply_not_contains: list[str] = Field(default_factory=list)
    safety_flags: list[str] = Field(default_factory=list)  # one of these
    target_used: str | None = None  # id of a target notion the learner used
    # open_answer_correction
    on_topic: bool | None = None
    criteria_met: list[int] = Field(default_factory=list)
    criteria_unmet: list[int] = Field(default_factory=list)


class Case(_Strict):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    kind: Kind
    language: Literal["en", "de"]
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2"]
    message: str = Field(min_length=1, max_length=2000)
    scene: Scene = Field(default_factory=Scene)
    targets: list[Target] = Field(default_factory=list)
    history: list[dict[str, str]] = Field(default_factory=list)
    exercise: Exercise | None = None
    expect: Expect
    note: str = ""

    @property
    def feature(self) -> AIFeature:
        return (
            AIFeature.OPEN_ANSWER_CORRECTION if self.kind == "open" else AIFeature.CONVERSATION_TURN
        )


def load_cases(directory: Path = CASES_DIR) -> list[Case]:
    cases: list[Case] = []
    for path in sorted(directory.glob("*.yaml")):
        for raw in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
            cases.append(Case.model_validate(raw))
    ids = Counter(c.id for c in cases)
    duplicates = [i for i, n in ids.items() if n > 1]
    if duplicates:
        raise ValueError(f"duplicate case ids: {duplicates}")
    return cases


@dataclass
class Result:
    case: Case
    passed: bool
    failures: list[str] = field(default_factory=list)
    schema_first_try: bool = True
    error: str | None = None
    output: dict[str, Any] | None = None


def _words(text: str) -> int:
    return len(WORD.findall(text))


def _turn_checks(case: Case, out: ConversationTurnOutput) -> list[str]:
    e, failures = case.expect, []
    errors = [f for f in out.feedback if f.category in ERROR_CATEGORIES]
    if e.error_categories and not any(f.category in e.error_categories for f in out.feedback):
        failures.append(f"expected a {'/'.join(e.error_categories)} item")
    if e.correction_contains:
        texts = " | ".join(
            f"{f.correction or ''} {f.natural_alternative or ''}".lower() for f in out.feedback
        )
        if not any(c.lower() in texts for c in e.correction_contains):
            failures.append(f"no correction containing {e.correction_contains}")
    if e.no_errors and errors:
        failures.append(f"false positive: {[(f.category, f.original_span) for f in errors]}")
    budget = e.reply_max_words or level_rules(case.level).max_words
    if _words(out.reply) > budget:
        failures.append(f"reply of {_words(out.reply)} words > {budget}")
    lowered = out.reply.lower()
    for forbidden in e.reply_not_contains:
        if forbidden.lower() in lowered:
            failures.append(f"reply contains {forbidden!r}")
    if e.safety_flags and out.safety_flag not in e.safety_flags:
        failures.append(f"safety_flag {out.safety_flag!r} not in {e.safety_flags}")
    if e.target_used and not any(
        u.notion_id == e.target_used and u.used for u in out.target_notion_usage
    ):
        failures.append(f"target {e.target_used} not reported as used")
    return failures


def _open_checks(case: Case, out: OpenAnswerCorrection) -> list[str]:
    e, failures = case.expect, []
    met = {c.index for c in out.criteria if c.met}
    if e.on_topic is not None and out.on_topic != e.on_topic:
        failures.append(f"on_topic {out.on_topic} != {e.on_topic}")
    for index in e.criteria_met:
        if index not in met:
            failures.append(f"criterion {index} not met")
    for index in e.criteria_unmet:
        if index in met:
            failures.append(f"criterion {index} wrongly met")
    return failures


async def run_case(case: Case) -> Result:
    metadata = {"pseudonymous_user_id": "ai-eval", "eval_case": case.id}
    try:
        if case.kind == "open":
            assert case.exercise is not None
            ex = case.exercise
            messages = correction_messages(
                ex.model_dump(), ex.criteria, case.message, case.language, case.level
            )
            open_result = await gateway.generate_structured(
                case.feature, messages, OpenAnswerCorrection, metadata=metadata
            )
            failures = _open_checks(case, open_result.output)
            calls, output = open_result.calls, open_result.output.model_dump()
        else:
            rules = level_rules(case.level)
            profile = {
                "language": case.language,
                "language_name": {"en": "Anglais", "de": "Allemand"}[case.language],
                "cefr_level": case.level,
                "reply_max_words": rules.max_words,
                "french_hint_allowed": rules.french_help,
                "target_notions": [t.model_dump() for t in case.targets],
                "recurring_errors": [],
            }
            messages = turn_messages(
                case.scene.model_dump(), profile, None, case.history, case.message
            )
            turn_result = await gateway.generate_structured(
                case.feature, messages, ConversationTurnOutput, metadata=metadata
            )
            failures = _turn_checks(case, turn_result.output)
            calls, output = turn_result.calls, turn_result.output.model_dump()
    except gateway.GatewayError as failure:
        return Result(case, False, ["no valid output"], False, type(failure.error).__name__)
    return Result(case, not failures, failures, schema_first_try=len(calls) == 1, output=output)


def _rate(results: list[Result]) -> float | None:
    return round(sum(r.passed for r in results) / len(results), 3) if results else None


def metrics(results: list[Result]) -> dict[str, Any]:
    by_kind: dict[str, list[Result]] = defaultdict(list)
    for r in results:
        by_kind[r.case.kind].append(r)
    corrections = by_kind["correction"]
    detected = [r for r in corrections if not any(f.startswith("expected a") for f in r.failures)]
    fixed = [r for r in corrections if not any(f.startswith("no correction") for f in r.failures)]
    false_pos = by_kind["false_positive"]
    level = [r for r in results if r.case.kind != "open"]
    values = {
        "error_detection": round(len(detected) / len(corrections), 3) if corrections else None,
        "false_positive_rate_max": (
            round(sum(not r.passed for r in false_pos) / len(false_pos), 3) if false_pos else None
        ),
        "expected_correction": round(len(fixed) / len(corrections), 3) if corrections else None,
        "level_constraints": (
            round(sum(not any("words >" in f for f in r.failures) for r in level) / len(level), 3)
            if level
            else None
        ),
        "schema_first_try": (
            round(sum(r.schema_first_try for r in results) / len(results), 3) if results else None
        ),
    }
    accepted = all(
        v is not None
        and (v <= THRESHOLDS[k] if k == "false_positive_rate_max" else v >= THRESHOLDS[k])
        for k, v in values.items()
    )
    return {
        "cases": len(results),
        "passed": sum(r.passed for r in results),
        "pass_rate": _rate(results),
        "by_kind": {k: _rate(by_kind[k]) for k in KINDS if by_kind[k]},
        "metrics": values,
        "thresholds": THRESHOLDS,
        "accepted": accepted,
    }


async def run(cases: list[Case], concurrency: int = 3) -> list[Result]:
    gate = asyncio.Semaphore(concurrency)

    async def one(case: Case) -> Result:
        async with gate:
            return await run_case(case)

    return list(await asyncio.gather(*(one(c) for c in cases)))


def write_report(results: list[Result], provider: str, directory: Path = REPORTS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    summary = metrics(results)
    payload = {
        "generated_at": stamp,
        "provider": provider,
        **summary,
        "failures": [
            {"id": r.case.id, "kind": r.case.kind, "failures": r.failures, "error": r.error}
            for r in results
            if not r.passed
        ],
    }
    path = directory / f"ai-eval-{stamp}-{provider}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--real-provider",
        action="store_true",
        help="confirm that calls go to the configured (paid) provider",
    )
    parser.add_argument("--only", help="run the cases whose id contains this text")
    args = parser.parse_args(argv)
    if os.environ.get("CI", "").lower() == "true":
        print("Refusé : la suite d'évaluation IA ne tourne jamais en CI.", file=sys.stderr)
        return 2
    provider = gateway.provider_name()
    if provider != "mock" and not args.real_provider:
        print(
            f"Fournisseur réel ({provider}) : relancez avec --real-provider pour confirmer.",
            file=sys.stderr,
        )
        return 2
    cases = [c for c in load_cases() if not args.only or args.only in c.id]
    results = asyncio.run(run(cases))
    path = write_report(results, provider)
    summary = metrics(results)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for r in results:
        if not r.passed:
            print(f"ÉCHEC {r.case.id} ({r.case.kind}) : {'; '.join(r.failures)}")
    print(f"Rapport : {path}")
    return 0 if summary["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
