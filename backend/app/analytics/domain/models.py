"""Small read models; no replay, prompts or database objects cross this boundary."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.evaluations.domain.models import EvaluationResult
from app.scenarios.domain.models import SpinLayer
from app.simulations.domain.models import Outcome, SimulationStatus

SAMPLE_LIMIT = 500
PAGE_SIZE = 20


class AssistanceFilter(StrEnum):
    ALL = "ALL"
    ASSISTED = "ASSISTED"
    UNASSISTED = "UNASSISTED"


class EvaluationState(StrEnum):
    NOT_REQUESTED = "NOT_REQUESTED"
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    INVALID = "INVALID"


@dataclass(frozen=True, slots=True)
class DashboardFilter:
    since: datetime
    until: datetime
    scenario_id: UUID | None = None
    assistance: AssistanceFilter = AssistanceFilter.ALL
    page: int = 1


@dataclass(frozen=True, slots=True)
class Attempt:
    simulation_id: UUID
    scenario_id: UUID
    scenario_version_id: UUID
    scenario_title: str
    version_number: int
    started_at: datetime
    ended_at: datetime | None
    status: SimulationStatus
    outcome: Outcome | None
    needs_coach_resolution: bool
    evaluation_status: EvaluationState
    result: EvaluationResult | None = None


@dataclass(frozen=True, slots=True)
class HistoryItem:
    simulation_id: UUID
    scenario_id: UUID
    scenario_version_id: UUID
    scenario_title: str
    version_number: int
    started_at: datetime
    ended_at: datetime | None
    status: SimulationStatus
    outcome: Outcome | None
    needs_coach_resolution: bool
    evaluation_status: EvaluationState
    overall: float | None
    assisted: bool | None


@dataclass(frozen=True, slots=True)
class ScenarioOption:
    id: UUID
    title: str


@dataclass(frozen=True, slots=True)
class AssignedScenario:
    id: UUID
    scenario_id: UUID
    scenario_version_id: UUID
    scenario_title: str
    version_number: int
    assigned_at: datetime
    due_at: datetime | None
    completed_attempts: int
    available: bool


@dataclass(frozen=True, slots=True)
class SpinProgress:
    layer: SpinLayer
    score: float | None
    evaluated_attempts: int
    first_score: float | None
    latest_score: float | None


@dataclass(frozen=True, slots=True)
class TrendPoint:
    simulation_id: UUID
    occurred_at: datetime
    overall: float


@dataclass(frozen=True, slots=True)
class EvidenceWeakness:
    simulation_id: UUID
    criterion: str
    explanation: str
    quote: str
    turn_id: UUID


@dataclass(frozen=True, slots=True)
class Comparison:
    scenario_title: str
    scenario_version_id: UUID
    version_number: int
    baseline_id: UUID
    latest_id: UUID
    baseline_score: float
    latest_score: float
    delta: float
    attempts: int


@dataclass(frozen=True, slots=True)
class PerformanceSeries:
    rubric_version: int
    assisted: bool
    semantic_status: str
    provider: str | None
    model: str | None
    evaluated_attempts: int
    mean_overall: float
    spin: tuple[SpinProgress, ...]
    trend: tuple[TrendPoint, ...]
    weaknesses: tuple[EvidenceWeakness, ...]
    comparisons: tuple[Comparison, ...]


@dataclass(frozen=True, slots=True)
class SdrDashboard:
    since: datetime
    until: datetime
    total_attempts: int
    sampled_attempts: int
    sample_limit: int
    sample_truncated: bool
    page: int
    page_size: int
    history: tuple[HistoryItem, ...]
    series: tuple[PerformanceSeries, ...]
    scenarios: tuple[ScenarioOption, ...]
    assignments: tuple[AssignedScenario, ...]
