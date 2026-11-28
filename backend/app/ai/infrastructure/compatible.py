"""Bounded Chat Completions transport for configurable compatible endpoints."""

import asyncio
import json
import logging
import math
import random
import time
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError

from app.ai.application.contracts import (
    LLMFailure,
    LLMRequest,
    LLMResult,
    Message,
    Prompt,
    TokenUsage,
)
from app.shared.telemetry.ai import AIEvent, AIObserver, LoggingAIObserver, notify, references

_LOG = logging.getLogger("pein.ai")
_PROBE_PROMPT = Prompt("structured_capability", 1, 'Return exactly {"supported":true}.')
_PROBE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"supported": {"type": "boolean", "enum": [True]}},
    "required": ["supported"],
    "additionalProperties": False,
}


class _ReplyMessage(BaseModel):
    content: StrictStr | None = None
    refusal: StrictStr | None = None


class _Choice(BaseModel):
    message: _ReplyMessage
    finish_reason: StrictStr


class _Usage(BaseModel):
    model_config = ConfigDict(strict=True)
    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    cost: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")


class _Envelope(BaseModel):
    model: StrictStr = Field(min_length=1, max_length=200)
    choices: list[_Choice] = Field(min_length=1, max_length=1)
    usage: _Usage | None = None
    cost: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")


def _object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError("Non-finite JSON value")


def _finite_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite JSON value")
    return result


class OpenAICompatibleLLMAdapter:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        max_retries: int = 1,
        concurrency: int = 4,
        token_parameter: Literal["max_tokens", "max_completion_tokens"] = "max_tokens",
        retry_delay: float = 0.2,
        observer: AIObserver | None = None,
    ) -> None:
        self._client = client
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._api_key = api_key
        self._max_retries = max_retries
        self._slots = asyncio.Semaphore(concurrency)
        self._capability_lock = asyncio.Lock()
        self._verified = False
        self._token_parameter = token_parameter
        self._retry_delay = retry_delay
        self._observer = observer or LoggingAIObserver()

    async def complete(self, request: LLMRequest) -> LLMResult:
        if sum(len(item.content) for item in request.messages) + len(request.prompt.text) > 60000:
            raise LLMFailure("input_budget")
        output_limit = 6000 if request.operation == "scenario_generation" else 2000
        if (
            not 1 <= request.max_output_tokens <= output_limit
            or not 0 < request.timeout_seconds <= 60
        ):
            raise LLMFailure("invalid_budget")
        try:
            async with asyncio.timeout(request.timeout_seconds), self._slots:
                async with self._capability_lock:
                    if not self._verified:
                        probe = LLMRequest(
                            "capability_probe",
                            _PROBE_PROMPT,
                            (Message("user", "Check structured output support."),),
                            _PROBE_SCHEMA,
                            40,
                            request.timeout_seconds,
                            reference=request.reference,
                        )
                        result = await self._request(probe)
                        if (
                            result.data != {"supported": True}
                            or type(result.data["supported"]) is not bool
                        ):
                            raise LLMFailure("incompatible_provider")
                        self._verified = True
                return await self._request(request)
        except TimeoutError as error:
            _LOG.info(
                "ai.deadline", extra={"operation": request.operation, **dict(request.reference)}
            )
            raise LLMFailure("timeout") from error

    async def _request(self, request: LLMRequest) -> LLMResult:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = "Bearer " + self._api_key
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": request.prompt.text},
                *({"role": item.role, "content": item.content} for item in request.messages),
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.operation,
                    "strict": True,
                    "schema": request.schema,
                },
            },
            self._token_parameter: request.max_output_tokens,
            "stream": False,
        }
        total_started = time.monotonic()
        for attempt in range(1, self._max_retries + 2):
            started = time.monotonic()
            code = "success"
            transient = False
            envelope: _Envelope | None = None
            try:
                async with self._client.stream(
                    "POST",
                    self._url,
                    json=payload,
                    headers=headers,
                    timeout=request.timeout_seconds,
                    follow_redirects=False,
                ) as response:
                    status = response.status_code
                    if status != 200:
                        code = (
                            "authentication"
                            if status in {401, 403}
                            else "incompatible_provider"
                            if status in {400, 404, 422}
                            else "transient"
                            if status in {408, 429, 500, 502, 503, 504}
                            else "provider_rejected"
                        )
                        transient = code == "transient"
                        raise LLMFailure(code)
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        data.extend(chunk)
                        if len(data) > 131072:
                            raise LLMFailure("output_budget")
                    envelope = _Envelope.model_validate_json(data)
                    choice = envelope.choices[0]
                    if choice.message.refusal:
                        raise LLMFailure("refusal")
                    if choice.finish_reason != "stop" or choice.message.content is None:
                        raise LLMFailure("incomplete_output")
                    output: object = json.loads(
                        choice.message.content,
                        object_pairs_hook=_object_pairs,
                        parse_constant=_invalid_constant,
                        parse_float=_finite_float,
                    )
                    if not isinstance(output, dict):
                        raise LLMFailure("invalid_output")
                    return LLMResult(
                        output,
                        "openai_compatible",
                        envelope.model,
                        TokenUsage(
                            envelope.usage.prompt_tokens if envelope.usage else None,
                            envelope.usage.completion_tokens if envelope.usage else None,
                            envelope.cost
                            if envelope.cost is not None
                            else envelope.usage.cost
                            if envelope.usage
                            else None,
                            envelope.currency
                            or (envelope.usage.currency if envelope.usage else None),
                        ),
                        int((time.monotonic() - total_started) * 1000),
                        attempt,
                    )
            except httpx.TimeoutException:
                code, transient = "timeout", True
            except httpx.TransportError:
                code, transient = "transport", True
            except (ValidationError, ValueError, RecursionError):
                code = "invalid_output"
            except LLMFailure as error:
                code = error.code
            except asyncio.CancelledError:
                code = "cancelled"
                raise
            except Exception:
                code = "error"
                raise
            finally:
                notify(
                    self._observer,
                    AIEvent(
                        operation=request.operation,
                        provider="openai_compatible",
                        model=envelope.model if envelope else self._model,
                        prompt_name=request.prompt.name,
                        prompt_version=request.prompt.version,
                        prompt_hash=request.prompt.digest,
                        attempt=attempt,
                        status=code,
                        latency_ms=int((time.monotonic() - started) * 1000),
                        input_tokens=envelope.usage.prompt_tokens
                        if envelope and envelope.usage
                        else None,
                        output_tokens=envelope.usage.completion_tokens
                        if envelope and envelope.usage
                        else None,
                        cost=envelope.cost
                        if envelope and envelope.cost is not None
                        else envelope.usage.cost
                        if envelope and envelope.usage
                        else None,
                        currency=envelope.currency
                        or (envelope.usage.currency if envelope.usage else None)
                        if envelope
                        else None,
                        **references(request.reference),
                    ),
                )
            if not transient or attempt > self._max_retries:
                raise LLMFailure(code)
            await asyncio.sleep(self._retry_delay * 2 ** (attempt - 1) * random.uniform(0.5, 1.5))
        raise LLMFailure("provider_rejected")
