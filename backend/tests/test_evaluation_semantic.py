from dataclasses import replace
from uuid import uuid4

import pytest

from app.ai.application.contracts import LLMFailure
from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.evaluations.application.semantic import SemanticEvaluator
from app.evaluations.domain.scoring import evaluate, with_semantic
from app.simulations.domain.models import Speaker
from tests.test_evaluation_domain import completed_replay


def finding(turn_id: str, **changes: object) -> dict[str, object]:
    return {
        "criterion": "QUESTION_QUALITY",
        "grade": "STRONG",
        "confidence": 90,
        "explanation": "La pregunta explora un tema concreto con formulación abierta.",
        "citations": [
            {"turn_id": turn_id, "start": 0, "quote": "¿Cómo gestionáis la certificación?"}
        ],
        **changes,
    }


async def test_evidenced_semantic_score_cannot_change_objective_overall() -> None:
    replay, sealed = completed_replay()
    provider = FakeStructuredLLMAdapter([{"findings": [finding(str(replay.turns[0].id))]}])
    judgment = await SemanticEvaluator(provider).evaluate(replay)
    assert judgment.status == "ASSESSED" and judgment.feedback[0].accepted
    result = with_semantic(evaluate(replay, sealed), judgment)
    assert result.overall == 0
    assert next(item for item in result.dimensions if item.name == "QUESTION_QUALITY").score == 100
    assert sealed.facts[2].description not in provider.requests[0].messages[-1].content
    assert "rubric" not in provider.requests[0].messages[-1].content
    assert judgment.prompt_version == 1 and judgment.prompt_hash


@pytest.mark.parametrize(
    "change",
    [
        {"confidence": True},
        {"overall": 100},
        {"grade": "PERFECT"},
        {"citations": []},
        {"citations": [{"turn_id": str(uuid4()), "start": 0, "quote": "Inventada"}]},
        {
            "citations": [
                {"turn_id": "current", "start": 1, "quote": "¿Cómo gestionáis la certificación?"}
            ]
        },
    ],
)
async def test_invalid_or_invented_evidence_fails(change: dict[str, object]) -> None:
    replay, _ = completed_replay()
    if (
        change.get("citations")
        and isinstance(change["citations"], list)
        and change["citations"][0]["turn_id"] == "current"
    ):
        change["citations"][0]["turn_id"] = str(replay.turns[0].id)
    provider = FakeStructuredLLMAdapter(
        [{"findings": [finding(str(replay.turns[0].id), **change)]}]
    )
    with pytest.raises(LLMFailure, match="respuesta válida"):
        await SemanticEvaluator(provider).evaluate(replay)


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"confidence": 79}, "LOW_CONFIDENCE"),
        ({"criterion": "LISTENING"}, "MISSING_DIALOGUE_PAIR"),
        ({"criterion": "REFORMULATION"}, "MISSING_DIALOGUE_PAIR"),
    ],
)
async def test_unsubstantiated_judgments_are_retained_unscored(
    change: dict[str, object], reason: str
) -> None:
    replay, sealed = completed_replay()
    provider = FakeStructuredLLMAdapter(
        [{"findings": [finding(str(replay.turns[0].id), **change)]}]
    )
    judgment = await SemanticEvaluator(provider).evaluate(replay)
    assert not judgment.feedback[0].accepted and judgment.feedback[0].rejection_reason == reason
    assert all(
        item.score is None
        for item in with_semantic(evaluate(replay, sealed), judgment).dimensions[2:]
    )


async def test_duplicate_criteria_are_rejected() -> None:
    replay, _ = completed_replay()
    item = finding(str(replay.turns[0].id))
    with pytest.raises(LLMFailure):
        await SemanticEvaluator(FakeStructuredLLMAdapter([{"findings": [item, item]}])).evaluate(
            replay
        )


async def test_listening_needs_both_speakers_in_causal_order() -> None:
    replay, _ = completed_replay()
    reply = replace(
        replay.turns[0], id=uuid4(), turn_index=3, text="Entonces la certificación caducó."
    )
    replay = replace(replay, turns=(*replay.turns, reply))
    item = finding(
        str(reply.id),
        criterion="LISTENING",
        citations=[
            {"turn_id": str(replay.turns[1].id), "start": 0, "quote": replay.turns[1].text},
            {"turn_id": str(reply.id), "start": 0, "quote": reply.text},
        ],
    )
    result = await SemanticEvaluator(FakeStructuredLLMAdapter([{"findings": [item]}])).evaluate(
        replay
    )
    assert result.feedback[0].accepted
    assert result.feedback[0].citations[0].speaker is Speaker.PROSPECT
    assert result.feedback[0].citations[1].speaker is Speaker.SDR


async def test_fake_empty_and_oversize_are_explicit() -> None:
    replay, _ = completed_replay()
    provider = FakeStructuredLLMAdapter()
    assert (await SemanticEvaluator(provider).evaluate(replay)).status == "FAKE_NOT_ASSESSED"
    assert (
        await SemanticEvaluator(provider).evaluate(replace(replay, turns=()))
    ).status == "NO_TRANSCRIPT"
    repeated = tuple(replace(replay.turns[0], id=uuid4()) for _ in range(101))
    assert (
        await SemanticEvaluator(provider).evaluate(replace(replay, turns=repeated))
    ).status == "SKIPPED_INPUT_LIMIT"
    assert len(provider.requests) == 1
