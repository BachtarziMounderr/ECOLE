"""Google Gemini adapter (DEC-068): REST `generateContent` with JSON structured output.

Only this file knows the vendor's wire format. It sends the conversation, asks for JSON that
matches the request's schema and maps HTTP failures to the normalized AIError family. The
output is still revalidated by the gateway: the provider is never trusted.

No SDK: one HTTPS call with httpx (already a dependency). No user identifier is sent."""

import json
import time
from typing import Any, ClassVar

import httpx

from app.integrations.llm.types import (
    AIError,
    LLMRequest,
    LLMResponse,
    OutputValidationError,
    ProviderRateLimitedError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

API_BASE = "https://generativelanguage.googleapis.com/v1beta"

# Tests inject an httpx.MockTransport here; production uses the default network transport.
TRANSPORT: httpx.AsyncBaseTransport | None = None


class ProviderConfigError(AIError):
    """Bad or missing key, unknown model, region not served: retrying cannot help."""

    code = "provider_misconfigured"


class ProviderRefusedError(AIError):
    """The provider blocked the prompt or the answer (safety, recitation...)."""

    code = "provider_refused"


_BLOCKED = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "LANGUAGE"}


def _contents(request: LLMRequest) -> tuple[str, list[dict[str, Any]]]:
    system = "\n\n".join(m.content for m in request.messages if m.role == "system")
    contents = [
        {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
        for m in request.messages
        if m.role != "system"
    ]
    return system, contents


def _error_message(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
        return f"{response.status_code} {error.get('status', '')}: {error.get('message', '')}"[:300]
    except ValueError:
        return f"{response.status_code}"


class GeminiProvider:
    name = "gemini"
    # Models that refused `responseJsonSchema` (HTTP 400): the schema then goes in the prompt.
    _schema_rejected: ClassVar[set[str]] = set()

    def __init__(self, api_key: str) -> None:
        if not api_key:
            raise ProviderConfigError("GEMINI_API_KEY is empty")
        self._api_key = api_key

    def _body(self, request: LLMRequest, model: str, *, native_schema: bool) -> dict[str, Any]:
        system, contents = _contents(request)
        config: dict[str, Any] = {
            "temperature": request.temperature,
            "maxOutputTokens": request.max_output_tokens,
            "responseMimeType": "application/json",
        }
        if native_schema:
            config["responseJsonSchema"] = request.output_schema
        else:
            system += "\n\nThe JSON object you return must match this JSON Schema:\n" + json.dumps(
                request.output_schema, ensure_ascii=False
            )
        body: dict[str, Any] = {"contents": contents, "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return body

    async def _post(self, model: str, body: dict[str, Any], timeout_s: float) -> httpx.Response:
        async with httpx.AsyncClient(transport=TRANSPORT, timeout=timeout_s) as client:
            try:
                return await client.post(
                    f"{API_BASE}/models/{model}:generateContent",
                    json=body,
                    headers={"x-goog-api-key": self._api_key},
                )
            except httpx.TimeoutException as exc:
                raise ProviderTimeoutError("gemini timeout") from exc
            except httpx.HTTPError as exc:
                raise ProviderUnavailableError(f"gemini network error: {exc}"[:300]) from exc

    async def complete(self, request: LLMRequest, model: str) -> LLMResponse:
        started = time.monotonic()
        native = model not in self._schema_rejected
        response = await self._post(
            model, self._body(request, model, native_schema=native), request.timeout_s
        )
        if response.status_code == 400 and native and "schema" in response.text.casefold():
            # This model does not accept our JSON Schema: describe it in the prompt instead.
            self._schema_rejected.add(model)
            response = await self._post(
                model, self._body(request, model, native_schema=False), request.timeout_s
            )
        status = response.status_code
        if status == 429:
            raise ProviderRateLimitedError(_error_message(response))
        if status in (408, 504):
            raise ProviderTimeoutError(_error_message(response))
        if status >= 500:
            raise ProviderUnavailableError(_error_message(response))
        if status != 200:
            raise ProviderConfigError(_error_message(response))

        data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidate")
            raise ProviderRefusedError(f"prompt blocked: {reason}")
        candidate = candidates[0]
        finish = str(candidate.get("finishReason", "STOP"))
        if finish in _BLOCKED:
            raise ProviderRefusedError(f"answer blocked: {finish}")
        parts = (candidate.get("content") or {}).get("parts") or []
        # Thinking models may return thought parts first: keep only the answer text.
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text:
            raise OutputValidationError(f"empty answer (finish reason {finish})")
        usage = data.get("usageMetadata") or {}
        return LLMResponse(
            raw_text=text,
            input_tokens=int(usage.get("promptTokenCount", 0)),
            output_tokens=int(usage.get("candidatesTokenCount", 0))
            + int(usage.get("thoughtsTokenCount", 0)),
            provider=self.name,
            model=str(data.get("modelVersion") or model),
            latency_ms=int((time.monotonic() - started) * 1000),
            finish_reason=finish.lower(),
        )
