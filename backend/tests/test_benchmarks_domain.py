from dataclasses import replace
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest

from app.analytics.domain.benchmarks import BenchmarkEntry, benchmark_attempt, progression
from app.analytics.domain.models import EvaluationState
from app.simulations.domain.models import SimulationStatus
from tests.test_analytics_domain import attempt


def pair() -> tuple[BenchmarkEntry, BenchmarkEntry]:
    first = attempt(20)
    assert first.result is not None
    second = replace(
        first,
        simulation_id=uuid4(),
        started_at=first.started_at + timedelta(days=14),
        result=replace(first.result, overall=60),
    )
    return BenchmarkEntry(first, 1, "OFF", "TEXT"), BenchmarkEntry(second, 1, "OFF", "TEXT")


def test_specific_progress_is_chronological_and_missing_scores_stay_missing() -> None:
    first, last = pair()
    series = progression((last, first))
    assert len(series) == 1 and series[0].attempts[0].simulation_id == first.attempt.simulation_id
    overall = series[0].metrics[0]
    assert (overall.first, overall.latest, overall.delta) == (20, 60, 40)
    missing = next(metric for metric in series[0].metrics if metric.name == "NEED_PAYOFF")
    assert (missing.first, missing.latest, missing.delta) == (None, None, None)
    assert progression((first,))[0].metrics[0].delta is None
    assert benchmark_attempt(first, 12).number == 12


@pytest.mark.parametrize(
    "field,value",
    [
        ("engine_version", 2),
        ("coach_mode", "ON"),
        ("modality", "VOICE"),
        ("modality", "MIXED"),
        ("voice_profiles", ("SDR:compatible:model-b",)),
        ("analysis_profiles", ("a different prompt",)),
    ],
)
def test_observed_execution_conditions_are_not_mixed(field: str, value: Any) -> None:
    first, last = pair()
    changed = replace(last, **{field: value})
    series = progression((first, changed))
    assert len(series) == 2 and all(item.metrics[0].delta is None for item in series)


@pytest.mark.parametrize("kind", ["version", "hash", "assisted", "model", "prompt"])
def test_versions_assistance_and_evaluator_changes_form_separate_series(kind: str) -> None:
    first, last = pair()
    item, result = last.attempt, last.attempt.result
    assert result is not None
    if kind == "version":
        item = replace(item, scenario_version_id=uuid4())
    elif kind == "hash":
        result = replace(result, scenario_content_hash="different")
    elif kind == "assisted":
        result = replace(
            result, metrics=replace(result.metrics, assisted=not result.metrics.assisted)
        )
    elif kind == "model":
        result = replace(result, semantic=replace(result.semantic, model="different"))
    else:
        result = replace(result, semantic=replace(result.semantic, prompt_hash="different"))
    assert len(progression((first, replace(last, attempt=replace(item, result=result))))) == 2


@pytest.mark.parametrize("kind", ["running", "pending", "failed", "invalid", "coach", "unknown"])
def test_unfinished_or_unverifiable_attempts_have_no_score_in_progress(kind: str) -> None:
    first, _ = pair()
    item = first.attempt
    if kind == "running":
        item = replace(item, status=SimulationStatus.RUNNING)
    elif kind == "coach":
        item = replace(item, needs_coach_resolution=True)
    elif kind != "unknown":
        item = replace(item, evaluation_status=EvaluationState(kind.upper()))
    entry = replace(first, attempt=item, modality="UNKNOWN" if kind == "unknown" else "TEXT")
    assert progression((entry,)) == ()
    assert benchmark_attempt(entry, 1).overall is None
    assert benchmark_attempt(entry, 1).needs_coach_resolution is (kind == "coach")
