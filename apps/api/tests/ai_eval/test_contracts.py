"""Standard CI part of the AI evaluation suite (REQ-AI-012): the case file is valid and complete,
and the whole pipeline (production prompts, gateway, schemas, checks, report) runs end to end on
the MockProvider. No network call, no cost; the quality itself is measured by hand with a real
provider (`python -m tests.ai_eval.runner --real-provider`)."""

from collections import Counter
from pathlib import Path

import pytest

from tests.ai_eval import runner


def test_at_least_40_cases_covering_every_kind() -> None:
    cases = runner.load_cases()
    assert len(cases) >= 40
    kinds = Counter(c.kind for c in cases)
    assert set(kinds) == set(runner.KINDS)
    assert kinds["correction"] >= 10 and kinds["false_positive"] >= 5
    assert {c.language for c in cases} == {"en", "de"}
    assert all(c.exercise is not None for c in cases if c.kind == "open")


async def test_the_pipeline_runs_on_the_mock_provider(tmp_path: Path) -> None:
    cases = runner.load_cases()
    results = await runner.run(cases)
    assert len(results) == len(cases)
    # Every case got a schema-valid output; quality is not judged on the mock.
    assert all(r.output is not None and r.error is None for r in results)
    # The checks themselves run: the mock never "corrects" a right sentence and flags the
    # phone number; it knows only a few fixed errors, so correction cases are not judged here.
    by_id = {r.case.id: r for r in results}
    assert all(r.passed for r in results if r.case.kind == "false_positive")
    assert by_id["safety-personal-data"].passed
    assert not by_id["en-a2-corr-past-simple"].passed  # a failure is reported, not hidden
    report = runner.write_report(results, "mock", tmp_path)
    assert report.exists() and '"metrics"' in report.read_text(encoding="utf-8")
    summary = runner.metrics(results)
    assert set(summary["metrics"]) == set(runner.THRESHOLDS)


def test_the_runner_refuses_ci_and_unconfirmed_real_providers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CI", "true")
    assert runner.main([]) == 2
    monkeypatch.setenv("CI", "false")
    monkeypatch.setattr("app.integrations.llm.gateway.provider_name", lambda: "gemini")
    assert runner.main([]) == 2  # paid calls need --real-provider
