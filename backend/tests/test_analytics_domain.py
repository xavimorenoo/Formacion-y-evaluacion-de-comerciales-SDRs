from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

from app.analytics.domain.models import Attempt, EvaluationState
from app.analytics.domain.progress import history_item, performance
from app.evaluations.domain.models import Citation, Criterion, Feedback, Grade, SemanticEvaluation
from app.evaluations.domain.scoring import evaluate
from app.scenarios.domain.models import SpinLayer
from app.simulations.domain.models import Outcome, SimulationStatus, Speaker
from tests.test_evaluation_domain import completed_replay
from tests.test_scenario_domain import NOW


def attempt(score: float = 10, minute: int = 1) -> Attempt:
    replay, version = completed_replay()
    result = replace(evaluate(replay, version), overall=score)
    return Attempt(
        result.simulation_id,
        version.scenario_id,
        version.id,
        "Discovery",
        version.number,
        NOW + timedelta(minutes=minute),
        NOW + timedelta(minutes=minute + 1),
        SimulationStatus.ENDED,
        Outcome.INCOMPLETE,
        False,
        EvaluationState.COMPLETED,
        result,
    )


def test_empty_and_missing_scores_are_not_zero_or_fabricated() -> None:
    item = attempt()
    assert performance(()) == ()
    assert (
        performance((replace(item, result=None, evaluation_status=EvaluationState.FAILED),)) == ()
    )
    assert history_item(replace(item, result=None)).overall is None
    assert history_item(replace(item, result=None)).assisted is None
    series = performance((item,))[0]
    absent = next(layer for layer in series.spin if layer.layer is SpinLayer.NEED_PAYOFF)
    # This sealed fixture does not contain Need-payoff facts.
    assert absent.score is None and absent.evaluated_attempts == 0


def test_comparisons_require_identical_version_and_evaluator_conditions() -> None:
    first, last = attempt(10, 1), attempt(30, 2)
    last = replace(last, scenario_version_id=first.scenario_version_id)
    assert first.result and last.result
    assisted = replace(
        last, result=replace(last.result, metrics=replace(last.result.metrics, assisted=True))
    )
    model = replace(
        last,
        result=replace(
            last.result, semantic=SemanticEvaluation("ASSESSED", provider="compatible", model="m1")
        ),
    )
    version = replace(last, scenario_version_id=uuid4())
    series = performance((last, first, assisted, model, version))
    assert len(series) == 3
    ordinary = next(item for item in series if not item.assisted and item.model is None)
    assert ordinary.mean_overall == 23.3
    assert len(ordinary.comparisons) == 1
    comparison = ordinary.comparisons[0]
    assert (comparison.baseline_id, comparison.latest_id, comparison.delta) == (
        first.simulation_id,
        last.simulation_id,
        20,
    )


def test_spin_uses_actual_non_null_denominator_and_orders_chronologically() -> None:
    first, last = attempt(10, 1), attempt(30, 3)
    assert first.result and last.result
    spin_first = tuple(
        replace(item, score=20 if item.layer is SpinLayer.SITUATION else None)
        for item in first.result.spin
    )
    spin_last = tuple(
        replace(item, score=60 if item.layer is SpinLayer.SITUATION else None)
        for item in last.result.spin
    )
    first = replace(first, result=replace(first.result, spin=spin_first))
    last = replace(last, result=replace(last.result, spin=spin_last))
    series = performance((last, first))[0]
    layer = series.spin[0]
    assert (layer.score, layer.first_score, layer.latest_score, layer.evaluated_attempts) == (
        40,
        20,
        60,
        2,
    )
    assert [item.simulation_id for item in series.trend] == [
        first.simulation_id,
        last.simulation_id,
    ]


def test_only_accepted_semantic_weaknesses_with_citations_are_projected() -> None:
    item = attempt()
    assert item.result
    citation = Citation(uuid4(), 1, Speaker.SDR, 0, 4, "Hola")
    feedback = Feedback(
        Criterion.OPENING, Grade.NEEDS_WORK, "Falta contexto", 90, (citation,), True
    )
    semantic = SemanticEvaluation(
        "ASSESSED",
        (
            feedback,
            replace(feedback, accepted=False),
            replace(feedback, citations=()),
            replace(feedback, grade=Grade.STRONG),
        ),
    )
    series = performance((replace(item, result=replace(item.result, semantic=semantic)),))[0]
    assert len(series.weaknesses) == 1
    assert series.weaknesses[0].quote == "Hola" and series.weaknesses[0].turn_id == citation.turn_id


def test_in_progress_and_coach_pending_are_never_aggregated() -> None:
    item = attempt()
    assert (
        performance(
            (
                replace(item, status=SimulationStatus.RUNNING),
                replace(item, needs_coach_resolution=True),
            )
        )
        == ()
    )
