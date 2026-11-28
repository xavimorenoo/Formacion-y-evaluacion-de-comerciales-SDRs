"""Aggregate observed scores without mixing assistance, evaluator or rubric."""

from collections import defaultdict
from statistics import mean
from uuid import UUID

from app.analytics.domain.models import (
    Attempt,
    Comparison,
    EvidenceWeakness,
    HistoryItem,
    PerformanceSeries,
    SpinProgress,
    TrendPoint,
)
from app.evaluations.domain.models import Grade
from app.scenarios.domain.models import SpinLayer
from app.simulations.domain.models import SimulationStatus


def history_item(attempt: Attempt) -> HistoryItem:
    result = attempt.result
    return HistoryItem(
        attempt.simulation_id,
        attempt.scenario_id,
        attempt.scenario_version_id,
        attempt.scenario_title,
        attempt.version_number,
        attempt.started_at,
        attempt.ended_at,
        attempt.status,
        attempt.outcome,
        attempt.needs_coach_resolution,
        attempt.evaluation_status,
        result.overall if result else None,
        result.metrics.assisted if result else None,
    )


def performance(attempts: tuple[Attempt, ...]) -> tuple[PerformanceSeries, ...]:
    cohorts: dict[tuple[int, bool, str, str | None, str | None], list[Attempt]] = defaultdict(list)
    for attempt in sorted(attempts, key=lambda item: (item.started_at, item.simulation_id)):
        result = attempt.result
        if (
            attempt.status is not SimulationStatus.ENDED
            or attempt.needs_coach_resolution
            or result is None
        ):
            continue
        key = (
            result.rubric_version,
            result.metrics.assisted,
            result.semantic.status,
            result.semantic.provider,
            result.semantic.model,
        )
        cohorts[key].append(attempt)
    return tuple(_series(key, entries) for key, entries in cohorts.items())


def _series(
    key: tuple[int, bool, str, str | None, str | None], entries: list[Attempt]
) -> PerformanceSeries:
    spin: list[SpinProgress] = []
    for layer in SpinLayer:
        scores = [
            value.score
            for attempt in entries
            if attempt.result is not None
            for value in attempt.result.spin
            if value.layer is layer and value.score is not None
        ]
        spin.append(
            SpinProgress(
                layer,
                round(mean(scores), 1) if scores else None,
                len(scores),
                scores[0] if scores else None,
                scores[-1] if scores else None,
            )
        )
    weaknesses = tuple(
        EvidenceWeakness(
            attempt.simulation_id,
            item.criterion.value,
            item.explanation,
            item.citations[0].quote,
            item.citations[0].turn_id,
        )
        for attempt in reversed(entries)
        if attempt.result
        for item in attempt.result.semantic.feedback
        if item.accepted and item.grade is Grade.NEEDS_WORK and item.citations
    )[:5]
    groups: dict[UUID, list[Attempt]] = defaultdict(list)
    for attempt in entries:
        groups[attempt.scenario_version_id].append(attempt)
    comparisons: list[Comparison] = []
    for version_id, group in groups.items():
        if len(group) < 2:
            continue
        first, last = group[0], group[-1]
        assert first.result is not None and last.result is not None
        comparisons.append(
            Comparison(
                last.scenario_title,
                version_id,
                last.version_number,
                first.simulation_id,
                last.simulation_id,
                first.result.overall,
                last.result.overall,
                round(last.result.overall - first.result.overall, 1),
                len(group),
            )
        )
    results = [item.result for item in entries if item.result]
    return PerformanceSeries(
        *key,
        len(entries),
        round(mean(item.overall for item in results), 1),
        tuple(spin),
        tuple(
            TrendPoint(item.simulation_id, item.started_at, item.result.overall)
            for item in entries
            if item.result
        ),
        weaknesses,
        tuple(comparisons),
    )
