"""Progress on one sealed version, grouped by observed execution conditions."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.analytics.domain.models import Attempt, EvaluationState, TrendPoint
from app.simulations.domain.models import SimulationStatus

BENCHMARK_LIMIT = 100
BENCHMARK_PAGE_SIZE = 20


@dataclass(frozen=True, slots=True)
class BenchmarkVersion:
    scenario_version_id: UUID
    scenario_id: UUID
    title: str
    version_number: int
    available: bool
    total_attempts: int = 0


@dataclass(frozen=True, slots=True)
class BenchmarkConditions:
    engine_version: int
    rubric_version: int
    scenario_hash: str
    assisted: bool
    coach_mode: str
    modality: str
    voice_profiles: tuple[str, ...]
    analysis_profiles: tuple[str, ...]
    semantic_status: str
    evaluator_provider: str | None
    evaluator_model: str | None
    evaluator_prompt: str | None
    evaluator_prompt_version: int | None
    evaluator_prompt_hash: str | None


@dataclass(frozen=True, slots=True)
class BenchmarkEntry:
    attempt: Attempt
    engine_version: int
    coach_mode: str
    modality: str
    voice_profiles: tuple[str, ...] = ()
    analysis_profiles: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class BenchmarkAttempt:
    number: int
    simulation_id: UUID
    started_at: datetime
    status: str
    evaluation_status: str
    overall: float | None
    conditions: BenchmarkConditions | None
    exclusion: str | None
    needs_coach_resolution: bool = False


@dataclass(frozen=True, slots=True)
class BenchmarkMetric:
    name: str
    first: float | None
    latest: float | None
    delta: float | None


@dataclass(frozen=True, slots=True)
class BenchmarkSeries:
    conditions: BenchmarkConditions
    attempts: tuple[TrendPoint, ...]
    metrics: tuple[BenchmarkMetric, ...]


@dataclass(frozen=True, slots=True)
class BenchmarkScenario:
    version: BenchmarkVersion
    total_attempts: int
    sample_limit: int
    sample_truncated: bool
    page: int
    page_size: int
    history: tuple[BenchmarkAttempt, ...]
    series: tuple[BenchmarkSeries, ...]


def conditions(entry: BenchmarkEntry) -> BenchmarkConditions | None:
    attempt, result = entry.attempt, entry.attempt.result
    if (
        attempt.status is not SimulationStatus.ENDED
        or attempt.needs_coach_resolution
        or attempt.evaluation_status is not EvaluationState.COMPLETED
        or result is None
        or entry.modality == "UNKNOWN"
    ):
        return None
    semantic = result.semantic
    return BenchmarkConditions(
        entry.engine_version,
        result.rubric_version,
        result.scenario_content_hash,
        result.metrics.assisted,
        entry.coach_mode,
        entry.modality,
        entry.voice_profiles,
        entry.analysis_profiles,
        semantic.status,
        semantic.provider,
        semantic.model,
        semantic.prompt_name,
        semantic.prompt_version,
        semantic.prompt_hash,
    )


def benchmark_attempt(entry: BenchmarkEntry, number: int) -> BenchmarkAttempt:
    value = conditions(entry)
    attempt = entry.attempt
    reason = None
    if value is None:
        reason = (
            "Finaliza la llamada y resuelve el coach."
            if attempt.status is not SimulationStatus.ENDED or attempt.needs_coach_resolution
            else "No hay una evaluación completada y condiciones verificables."
        )
    return BenchmarkAttempt(
        number,
        attempt.simulation_id,
        attempt.started_at,
        attempt.status.value,
        attempt.evaluation_status.value,
        attempt.result.overall if value and attempt.result else None,
        value,
        reason,
        attempt.needs_coach_resolution,
    )


def progression(entries: tuple[BenchmarkEntry, ...]) -> tuple[BenchmarkSeries, ...]:
    # Include version ID in the internal key even when a caller supplies mixed input.
    groups: dict[tuple[UUID, BenchmarkConditions], list[BenchmarkEntry]] = defaultdict(list)
    for entry in sorted(
        entries, key=lambda row: (row.attempt.started_at, row.attempt.simulation_id)
    ):
        key = conditions(entry)
        if key:
            groups[(entry.attempt.scenario_version_id, key)].append(entry)
    output: list[BenchmarkSeries] = []
    for (_, key), group in groups.items():
        first, last = group[0].attempt.result, group[-1].attempt.result
        assert first is not None and last is not None
        baseline = {
            "Overall": first.overall,
            **{s.layer.value: s.score for s in first.spin},
            **{d.name: d.score for d in first.dimensions},
        }
        latest = {
            "Overall": last.overall,
            **{s.layer.value: s.score for s in last.spin},
            **{d.name: d.score for d in last.dimensions},
        }
        metrics = tuple(
            _metric(name, value, latest.get(name), len(group) > 1)
            for name, value in baseline.items()
        )
        output.append(
            BenchmarkSeries(
                key,
                tuple(
                    TrendPoint(
                        e.attempt.simulation_id, e.attempt.started_at, e.attempt.result.overall
                    )
                    for e in group
                    if e.attempt.result
                ),
                metrics,
            )
        )
    return tuple(output)


def _metric(name: str, first: float | None, latest: float | None, compare: bool) -> BenchmarkMetric:
    delta = (
        round(latest - first, 1) if compare and first is not None and latest is not None else None
    )
    return BenchmarkMetric(name, first, latest, delta)
