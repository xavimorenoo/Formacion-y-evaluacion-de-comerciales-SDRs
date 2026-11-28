import asyncio
import json
import logging
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest

from app.ai.application.contracts import LLMFailure, LLMRequest, Message
from app.ai.infrastructure.compatible import OpenAICompatibleLLMAdapter
from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.bootstrap.logging import JsonFormatter
from app.simulations.application.prospect import (
    PROSPECT_PROMPT,
    LLMProspectAgent,
    ProspectReplyPlan,
)
from app.simulations.domain.engine import SimulationEngine
from app.simulations.domain.models import ProspectContext, QuestionKind, TurnObservation
from tests.test_scenario_domain import NOW, persona, version


def request(timeout: float = 1) -> LLMRequest:
    return LLMRequest(
        "prospect_reply",
        PROSPECT_PROMPT,
        (Message("user", "private-transcript-marker"),),
        ProspectReplyPlan.model_json_schema(),
        timeout_seconds=timeout,
    )


def envelope(content: object, **changes: object) -> dict[str, object]:
    return {
        "model": "test-served-model",
        "choices": [{"message": {"content": json.dumps(content)}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 8},
        **changes,
    }


def is_probe(req: httpx.Request) -> bool:
    return bool(
        json.loads(req.content)["response_format"]["json_schema"]["name"] == "capability_probe"
    )


async def test_compatible_provider_probes_once_and_preserves_usage_and_safe_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seen: list[httpx.Request] = []

    def serve(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(
            200,
            json=envelope(
                {"supported": True}
                if is_probe(req)
                else {"act": "RESPOND", "bridge": "OPENER", "facts": []}
            ),
        )

    with caplog.at_level(logging.INFO, logger="pein.ai"):
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            adapter = OpenAICompatibleLLMAdapter(
                client,
                base_url="https://provider.invalid/v1",
                model="configured-model",
                api_key="test-private-key-marker",
            )
            first = await adapter.complete(request())
            await adapter.complete(request())
    assert len(seen) == 3
    assert first.usage.input_tokens == 12
    assert first.usage.output_tokens == 8
    assert first.model == "test-served-model"
    assert seen[1].url.path == "/v1/chat/completions"
    assert json.loads(seen[1].content)["response_format"]["json_schema"]["strict"] is True
    logs = " ".join(JsonFormatter().format(record) for record in caplog.records)
    assert "prompt_hash" in logs and "input_tokens" in logs
    assert "test-private-key-marker" not in logs and "private-transcript-marker" not in logs


@pytest.mark.parametrize("status", [401, 403, 400, 404, 422])
async def test_nontransient_errors_are_sanitized_and_never_retried(status: int) -> None:
    calls = 0

    def serve(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, text="secret-provider-body")

    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        adapter = OpenAICompatibleLLMAdapter(
            client, base_url="https://provider.invalid/v1", model="m"
        )
        with pytest.raises(LLMFailure) as failure:
            await adapter.complete(request())
    assert calls == 1 and "secret-provider-body" not in str(failure.value)


async def test_transient_error_retries_are_bounded() -> None:
    calls = 0

    def serve(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if is_probe(req):
            return httpx.Response(200, json=envelope({"supported": True}))
        return httpx.Response(429, text="private-error")

    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        adapter = OpenAICompatibleLLMAdapter(
            client,
            base_url="https://provider.invalid/v1",
            model="m",
            max_retries=1,
            retry_delay=0,
        )
        with pytest.raises(LLMFailure) as failure:
            await adapter.complete(request())
    assert calls == 3 and failure.value.code == "transient"


async def test_total_timeout_includes_capability_probe(caplog: pytest.LogCaptureFixture) -> None:
    async def serve(req: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.2)
        return httpx.Response(200, json=envelope({"supported": True}))

    with caplog.at_level(logging.INFO, logger="pein.ai"):
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            adapter = OpenAICompatibleLLMAdapter(
                client, base_url="https://provider.invalid/v1", model="m"
            )
            with pytest.raises(LLMFailure) as failure:
                await adapter.complete(request(0.01))
    assert failure.value.code == "timeout"
    attempts = [record for record in caplog.records if record.message == "ai.attempt"]
    assert len(attempts) == 1 and attempts[0].__dict__["status"] == "cancelled"
    assert any(record.message == "ai.deadline" for record in caplog.records)


@pytest.mark.parametrize(
    "response",
    [
        {"choices": []},
        {"choices": [{"message": {"content": "```json\n{}\n```"}, "finish_reason": "stop"}]},
        {"choices": [{"message": {"content": "{}"}, "finish_reason": "length"}]},
        {
            "choices": [
                {"message": {"content": "{}", "refusal": "refused"}, "finish_reason": "stop"}
            ]
        },
        {"choices": [{"message": {"content": '{"x":1,"x":2}'}, "finish_reason": "stop"}]},
        {"choices": [{"message": {"content": "[" * 3000 + "]" * 3000}, "finish_reason": "stop"}]},
        {"choices": [{"message": {"content": '{"value":1e900}'}, "finish_reason": "stop"}]},
    ],
)
async def test_invalid_envelopes_do_not_fall_back_to_text(response: dict[str, object]) -> None:
    def serve(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=envelope({"supported": True}) if is_probe(req) else envelope({}, **response)
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        adapter = OpenAICompatibleLLMAdapter(
            client, base_url="https://provider.invalid/v1", model="m"
        )
        with pytest.raises(LLMFailure):
            await adapter.complete(request())


async def test_provider_without_structured_capability_is_rejected_before_private_input() -> None:
    seen: list[httpx.Request] = []

    def serve(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json=envelope({"supported": False}))

    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        adapter = OpenAICompatibleLLMAdapter(
            client, base_url="https://provider.invalid/v1", model="m"
        )
        with pytest.raises(LLMFailure):
            await adapter.complete(request())
    assert len(seen) == 1 and b"private-transcript-marker" not in seen[0].content


def context() -> ProspectContext:
    sealed = version(persona=replace(persona(), skepticism=0))
    engine = SimulationEngine()
    started = engine.start(sealed, uuid4(), "Hipótesis", 1, NOW)
    return engine.prepare_turn(
        started.simulation,
        sealed,
        uuid4(),
        1,
        "¿Qué sucede?",
        TurnObservation(QuestionKind.OPEN, ("expired_certification",)),
        NOW,
    ).prospect_context


async def test_prospect_renders_only_sealed_descriptions_and_filters_hidden_keys() -> None:
    current = context()
    current = replace(current, state=replace(current.state, eligible_fact_keys=("hidden-marker",)))
    fake = FakeStructuredLLMAdapter(
        [
            {
                "act": "RESPOND",
                "bridge": "ACKNOWLEDGE",
                "facts": [{"key": "expired_certification", "variant": 0}],
            }
        ]
    )
    plan = await LLMProspectAgent(fake).respond(current)
    fact = next(item for item in current.available_facts if item.key == "expired_certification")
    assert plan.text == "Entiendo. " + fact.description
    assert "hidden-marker" not in fake.requests[0].messages[0].content
    assert "lost_contract" not in fake.requests[0].messages[0].content
    assert plan.reveal_fact_keys == (fact.key,)


@pytest.mark.parametrize(
    "plan",
    [
        {"act": "RESPOND", "bridge": "ACKNOWLEDGE", "facts": [], "text": "invented-secret"},
        {
            "act": "RESPOND",
            "bridge": "ACKNOWLEDGE",
            "facts": [{"key": "hidden-marker", "variant": 0}],
        },
        {
            "act": "RESPOND",
            "bridge": "ACKNOWLEDGE",
            "facts": [{"key": "expired_certification", "variant": 1}],
        },
        {"act": "ACCEPT_MEETING", "bridge": "ACKNOWLEDGE", "facts": []},
        {
            "act": "SILENCE",
            "bridge": "ACKNOWLEDGE",
            "facts": [{"key": "expired_certification", "variant": 0}],
        },
    ],
)
async def test_invalid_prospect_plans_never_publish_arbitrary_model_text(
    plan: dict[str, object],
) -> None:
    fake = FakeStructuredLLMAdapter([plan])
    with pytest.raises(LLMFailure) as failure:
        await LLMProspectAgent(fake).respond(context())
    assert failure.value.code == "invalid_plan"


async def test_public_fact_is_attributed_instead_of_confirming_it_as_current_truth() -> None:
    current = context()
    public = next(item for item in current.available_facts if item.is_public)
    fake = FakeStructuredLLMAdapter(
        [
            {
                "act": "RESPOND",
                "bridge": "ACKNOWLEDGE",
                "facts": [{"key": public.key, "variant": 0}],
            }
        ]
    )
    plan = await LLMProspectAgent(fake).respond(current)
    assert "Según la información pública: " + public.description in plan.text


async def test_provider_concurrency_is_bounded_and_missing_usage_remains_unknown() -> None:
    active = 0
    maximum = 0

    async def serve(req: httpx.Request) -> httpx.Response:
        nonlocal active, maximum
        active += 1
        maximum = max(active, maximum)
        try:
            await asyncio.sleep(0.01)
            return httpx.Response(
                200,
                json=envelope(
                    {"supported": True}
                    if is_probe(req)
                    else {"act": "RESPOND", "bridge": "OPENER", "facts": []},
                    usage=None,
                ),
            )
        finally:
            active -= 1

    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        adapter = OpenAICompatibleLLMAdapter(
            client, base_url="https://provider.invalid/v1", model="m", concurrency=2
        )
        results = await asyncio.gather(*(adapter.complete(request()) for _ in range(5)))
    assert maximum == 2
    assert all(result.usage.input_tokens is None for result in results)
    assert all(result.usage.cost is None for result in results)


async def test_reported_cost_is_preserved_without_estimating_a_price() -> None:
    def serve(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=envelope(
                {"supported": True}
                if is_probe(req)
                else {"act": "RESPOND", "bridge": "OPENER", "facts": []},
                cost=0.001,
                currency="EUR",
            ),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        adapter = OpenAICompatibleLLMAdapter(
            client, base_url="https://provider.invalid/v1", model="m"
        )
        result = await adapter.complete(request())
    assert result.usage.cost == 0.001 and result.usage.currency == "EUR"
