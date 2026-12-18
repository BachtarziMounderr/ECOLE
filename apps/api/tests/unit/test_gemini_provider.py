"""Gemini adapter and provider chain (DEC-068). No network: httpx.MockTransport stands in for
Google, so no real (or paid) call is ever made by the test suite."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from app.integrations.llm import gateway, gemini
from app.integrations.llm.gemini import GeminiProvider
from app.integrations.llm.types import AIFeature, LLMMessage, LLMRequest


class Answer(BaseModel):
    word: str


def _request() -> LLMRequest:
    return LLMRequest(
        feature=AIFeature.CONTENT_GENERATION,
        messages=[
            LLMMessage(role="system", content="You write exercises."),
            LLMMessage(role="user", content="<task>{}</task>"),
        ],
        output_schema=Answer.model_json_schema(),
        max_output_tokens=100,
        temperature=0.2,
        timeout_s=5,
    )


def _ok(text: str, **extra: Any) -> dict[str, Any]:
    return {
        "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP", **extra}],
        "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 5},
        "modelVersion": "gemini-test-001",
    }


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[httpx.Request]]:
    def install(*responses: httpx.Response) -> list[httpx.Request]:
        seen: list[httpx.Request] = []
        queue = list(responses)

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return queue.pop(0) if len(queue) > 1 else queue[0]

        monkeypatch.setattr(gemini, "TRANSPORT", httpx.MockTransport(handler))
        monkeypatch.setattr(GeminiProvider, "_schema_rejected", set())
        return seen

    return install


async def test_request_shape_and_parsed_answer(transport: Any) -> None:
    seen = transport(httpx.Response(200, json=_ok('{"word": "went"}')))
    response = await GeminiProvider("k-123").complete(_request(), "gemini-x")
    sent = seen[0]
    body = json.loads(sent.content)
    assert sent.url.path.endswith("/models/gemini-x:generateContent")
    assert sent.headers["x-goog-api-key"] == "k-123"
    assert "key=" not in str(sent.url)  # the key never travels in the URL (logs)
    assert body["systemInstruction"]["parts"][0]["text"] == "You write exercises."
    assert body["contents"] == [{"role": "user", "parts": [{"text": "<task>{}</task>"}]}]
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["generationConfig"]["responseJsonSchema"]["properties"]["word"]
    assert response.raw_text == '{"word": "went"}'
    assert (response.input_tokens, response.output_tokens) == (12, 5)
    assert response.model == "gemini-test-001" and response.provider == "gemini"


async def test_thought_parts_are_ignored(transport: Any) -> None:
    data = _ok("ignored")
    data["candidates"][0]["content"]["parts"] = [
        {"text": "thinking...", "thought": True},
        {"text": '{"word": "ran"}'},
    ]
    transport(httpx.Response(200, json=data))
    response = await GeminiProvider("k").complete(_request(), "m")
    assert response.raw_text == '{"word": "ran"}'


async def test_schema_refused_falls_back_to_schema_in_prompt(transport: Any) -> None:
    seen = transport(
        httpx.Response(
            400, json={"error": {"status": "INVALID_ARGUMENT", "message": "bad schema"}}
        ),
        httpx.Response(200, json=_ok('{"word": "saw"}')),
    )
    response = await GeminiProvider("k").complete(_request(), "m")
    retry = json.loads(seen[1].content)
    assert "responseJsonSchema" not in retry["generationConfig"]
    assert "JSON Schema" in retry["systemInstruction"]["parts"][0]["text"]
    assert response.raw_text == '{"word": "saw"}'


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (429, "provider_rate_limited"),
        (503, "provider_unavailable"),
        (500, "provider_unavailable"),
        (504, "provider_timeout"),
        (403, "provider_misconfigured"),
        (404, "provider_misconfigured"),
    ],
)
async def test_http_errors_are_normalized(transport: Any, status: int, code: str) -> None:
    transport(httpx.Response(status, json={"error": {"status": "X", "message": "nope"}}))
    with pytest.raises(gemini.AIError) as exc:
        await GeminiProvider("k").complete(_request(), "m")
    assert exc.value.code == code


async def test_blocked_answer_is_a_refusal(transport: Any) -> None:
    transport(httpx.Response(200, json=_ok("", finishReason="SAFETY")))
    with pytest.raises(gemini.ProviderRefusedError):
        await GeminiProvider("k").complete(_request(), "m")


async def test_missing_key_is_a_configuration_error() -> None:
    with pytest.raises(gemini.ProviderConfigError):
        GeminiProvider("")


async def test_gateway_uses_the_fallback_model(
    transport: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = gateway.get_settings()
    monkeypatch.setattr(settings, "llm_provider", "auto")
    monkeypatch.setattr(settings, "gemini_api_key", gemini_key("k"))
    monkeypatch.setattr(settings, "gemini_model", "main-model")
    monkeypatch.setattr(settings, "gemini_fallback_model", "backup-model")
    monkeypatch.setattr(gateway, "RETRY_BACKOFF_SECONDS", 0)
    seen = transport(
        httpx.Response(404, json={"error": {"status": "NOT_FOUND", "message": "no model"}}),
        httpx.Response(200, json=_ok('{"word": "ate"}')),
    )
    result = await gateway.generate_structured(
        AIFeature.CONTENT_GENERATION, _request().messages, Answer, metadata={}
    )
    assert result.output.word == "ate"
    assert [r.url.path.split("/")[-1] for r in seen] == [
        "main-model:generateContent",
        "backup-model:generateContent",
    ]
    assert [c.status for c in result.calls] == ["error", "ok"]


async def test_auto_without_key_stays_on_the_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = gateway.get_settings()
    monkeypatch.setattr(settings, "llm_provider", "auto")
    monkeypatch.setattr(settings, "gemini_api_key", gemini_key(""))
    assert gateway.provider_name() == "mock"


def gemini_key(value: str) -> Any:
    from pydantic import SecretStr

    return SecretStr(value)
