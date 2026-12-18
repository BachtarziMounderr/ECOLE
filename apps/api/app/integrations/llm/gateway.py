"""AIGateway (AI_ARCHITECTURE §2, §8, §13): one entry point for structured AI calls.

Phase 6A.3 scope: provider selection, timeout, retries with backoff, schema validation with a
single repair attempt, and a record of every call for `ai_usage`. The circuit breaker,
fallback provider and budgets come with the real providers (Phase 10, DEC-036)."""

import asyncio
import json
import time
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.integrations.llm.mock import MockProvider
from app.integrations.llm.types import (
    AIError,
    AIFeature,
    LLMMessage,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    OutputValidationError,
    ProviderRateLimitedError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

RETRY_BACKOFF_SECONDS = 1.0
MOCK_MODEL = "mock-1"


@dataclass(frozen=True)
class FeatureConfig:
    max_output_tokens: int
    temperature: float
    timeout_s: float
    retries: int


FEATURES = {
    AIFeature.CONTENT_GENERATION: FeatureConfig(4000, 0.4, 120, 2),
}


@dataclass
class CallRecord:
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    status: str  # ok | error | timeout


@dataclass
class GatewayResult[T: BaseModel]:
    output: T
    provider: str
    model: str
    calls: list[CallRecord] = field(default_factory=list)


@dataclass
class GatewayError(Exception):
    error: AIError
    calls: list[CallRecord]


def get_provider() -> tuple[LLMProvider, str]:
    name = get_settings().llm_provider
    if name == "mock":
        return MockProvider(), MOCK_MODEL
    # Real adapters are chosen and wired in Phase 10 (DEC-036).
    raise ProviderUnavailableError(f"provider '{name}' is not configured")


def _parse[T: BaseModel](schema: type[T], raw: str) -> T:
    try:
        return schema.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise OutputValidationError(str(exc)[:500]) from None


async def _call(
    provider: LLMProvider, model: str, request: LLMRequest, calls: list[CallRecord]
) -> LLMResponse:
    config = FEATURES[request.feature]
    for attempt in range(config.retries + 1):
        started = time.monotonic()
        try:
            response = await asyncio.wait_for(
                provider.complete(request, model), timeout=request.timeout_s
            )
        except (
            TimeoutError,
            ProviderTimeoutError,
            ProviderUnavailableError,
            ProviderRateLimitedError,
        ) as exc:
            timeout = isinstance(exc, (TimeoutError, ProviderTimeoutError))
            calls.append(
                CallRecord(
                    provider.name,
                    model,
                    0,
                    0,
                    int((time.monotonic() - started) * 1000),
                    "timeout" if timeout else "error",
                )
            )
            if attempt == config.retries:
                raise (
                    ProviderTimeoutError(str(exc))
                    if timeout
                    else exc
                    if isinstance(exc, AIError)
                    else ProviderUnavailableError(str(exc))
                ) from None
            await asyncio.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
            continue
        calls.append(
            CallRecord(
                response.provider,
                response.model,
                response.input_tokens,
                response.output_tokens,
                response.latency_ms,
                "ok",
            )
        )
        return response
    raise ProviderUnavailableError("no attempt made")  # pragma: no cover


async def generate_structured[T: BaseModel](
    feature: AIFeature,
    messages: list[LLMMessage],
    schema: type[T],
    *,
    metadata: dict[str, str],
) -> GatewayResult[T]:
    """Call the configured provider and return output that matches `schema`.
    Raises GatewayError (with the call records) when no valid output is obtained."""
    config = FEATURES[feature]
    calls: list[CallRecord] = []
    try:
        provider, model = get_provider()
        request = LLMRequest(
            feature=feature,
            messages=messages,
            output_schema=schema.model_json_schema(),
            max_output_tokens=config.max_output_tokens,
            temperature=config.temperature,
            timeout_s=config.timeout_s,
            metadata=metadata,
        )
        response = await _call(provider, model, request, calls)
        try:
            output = _parse(schema, response.raw_text)
        except OutputValidationError as first:
            # One repair attempt: the model sees its answer and the validation error.
            repair = request.model_copy(
                update={
                    "messages": [
                        *messages,
                        LLMMessage(role="assistant", content=response.raw_text[:20000]),
                        LLMMessage(
                            role="user",
                            content="Your answer did not match the schema: "
                            f"{first}. Answer again with one valid JSON object only.",
                        ),
                    ]
                }
            )
            response = await _call(provider, model, repair, calls)
            output = _parse(schema, response.raw_text)
    except AIError as exc:
        raise GatewayError(exc, calls) from exc
    return GatewayResult(
        output=output, provider=response.provider, model=response.model, calls=calls
    )
