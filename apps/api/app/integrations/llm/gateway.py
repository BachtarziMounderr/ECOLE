"""AIGateway (AI_ARCHITECTURE §2, §8, §13): one entry point for structured AI calls.

Provider selection (mock, or Gemini per DEC-068), timeout, retries with backoff, schema
validation with a single repair attempt, a fallback model when the main one is unavailable,
and a record of every call for `ai_usage`. Budgets and the pricing table come later."""

import asyncio
import json
import time
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.integrations.llm.gemini import GeminiProvider, ProviderConfigError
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
    AIFeature.CONTENT_GENERATION: FeatureConfig(8000, 0.4, 120, 2),
    AIFeature.PRACTICE_GENERATION: FeatureConfig(6000, 0.6, 60, 1),
    AIFeature.OPEN_ANSWER_CORRECTION: FeatureConfig(1500, 0.2, 30, 1),
    AIFeature.CONVERSATION_TURN: FeatureConfig(1500, 0.7, 30, 1),
    AIFeature.CONVERSATION_SUMMARY: FeatureConfig(1000, 0.2, 30, 1),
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


def provider_name() -> str:
    """`auto` = Gemini as soon as a key is configured, the offline mock otherwise."""
    settings = get_settings()
    name = settings.llm_provider
    if name == "auto":
        return "gemini" if settings.gemini_api_key.get_secret_value() else "mock"
    return name


def provider_chain() -> list[tuple[LLMProvider, str]]:
    """The models to try in order: the main one, then the fallback model if configured."""
    settings = get_settings()
    name = provider_name()
    if name == "mock":
        return [(MockProvider(), MOCK_MODEL)]
    if name == "gemini":
        provider = GeminiProvider(settings.gemini_api_key.get_secret_value())
        models = [settings.gemini_model]
        if settings.gemini_fallback_model and settings.gemini_fallback_model != models[0]:
            models.append(settings.gemini_fallback_model)
        return [(provider, model) for model in models]
    raise ProviderUnavailableError(f"provider '{name}' is not configured")


def get_provider() -> tuple[LLMProvider, str]:
    return provider_chain()[0]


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
        except AIError:
            # Not worth retrying (bad key, unknown model, refusal): recorded, then raised.
            calls.append(
                CallRecord(
                    provider.name, model, 0, 0, int((time.monotonic() - started) * 1000), "error"
                )
            )
            raise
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
        chain = provider_chain()
    except AIError as exc:
        raise GatewayError(exc, calls) from exc
    last: AIError = ProviderUnavailableError("no provider")
    for provider, model in chain:
        try:
            return await _generate(
                provider, model, feature, messages, schema, config, metadata, calls
            )
        except (ProviderUnavailableError, ProviderRateLimitedError, ProviderTimeoutError) as exc:
            last = exc  # the next model of the chain may still answer
        except AIError as exc:
            if isinstance(exc, ProviderConfigError) and model != chain[-1][1]:
                last = exc  # e.g. an unknown model name: try the fallback model
                continue
            raise GatewayError(exc, calls) from exc
    raise GatewayError(last, calls)


async def _generate[T: BaseModel](
    provider: LLMProvider,
    model: str,
    feature: AIFeature,
    messages: list[LLMMessage],
    schema: type[T],
    config: FeatureConfig,
    metadata: dict[str, str],
    calls: list[CallRecord],
) -> GatewayResult[T]:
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
    return GatewayResult(
        output=output, provider=response.provider, model=response.model, calls=calls
    )
