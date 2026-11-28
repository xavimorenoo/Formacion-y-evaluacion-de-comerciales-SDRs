"""Read models for current SDR teams, compatible comparisons and assignments."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.analytics.domain.models import AssignedScenario, Attempt, SdrDashboard
from app.scenarios.domain.models import SpinLayer


@dataclass(frozen=True, slots=True)
class TeamMember:
    id: UUID
    display_name: str


@dataclass(frozen=True, slots=True)
class TeamAttempt:
    member: TeamMember
    attempt: Attempt


@dataclass(frozen=True, slots=True)
class MemberSummary:
    member: TeamMember
    total_attempts: int
    last_attempt_at: datetime | None
    sampled_evaluations: int
    pending_assignments: int


@dataclass(frozen=True, slots=True)
class TeamSpin:
    layer: SpinLayer
    score: float | None
    evaluated_attempts: int
    participants: int


@dataclass(frozen=True, slots=True)
class WeaknessExample:
    member: TeamMember
    simulation_id: UUID
    quote: str
    explanation: str
    turn_id: UUID


@dataclass(frozen=True, slots=True)
class CommonWeakness:
    criterion: str
    participants: int
    attempts: int
    examples: tuple[WeaknessExample, ...]


@dataclass(frozen=True, slots=True)
class TeamSeries:
    rubric_version: int
    assisted: bool
    semantic_status: str
    provider: str | None
    model: str | None
    evaluated_attempts: int
    participants: int
    mean_overall: float
    spin: tuple[TeamSpin, ...]
    common_weaknesses: tuple[CommonWeakness, ...]


@dataclass(frozen=True, slots=True)
class PeerScore:
    member: TeamMember
    mean_overall: float
    evaluated_attempts: int


@dataclass(frozen=True, slots=True)
class PeerComparison:
    scenario_version_id: UUID
    scenario_title: str
    version_number: int
    rubric_version: int
    assisted: bool
    semantic_status: str
    provider: str | None
    model: str | None
    scores: tuple[PeerScore, ...]


@dataclass(frozen=True, slots=True)
class ScenarioAnalytics:
    scenario_id: UUID
    scenario_version_id: UUID
    title: str
    version_number: int
    sampled_attempts: int
    participants: int
    series: tuple[TeamSeries, ...]


@dataclass(frozen=True, slots=True)
class AssignmentView:
    assignment: AssignedScenario
    member: TeamMember
    cancelled_at: datetime | None


@dataclass(frozen=True, slots=True)
class AssignmentVersion:
    id: UUID
    scenario_id: UUID
    title: str
    number: int


@dataclass(frozen=True, slots=True)
class TeamDashboard:
    since: datetime
    until: datetime
    total_attempts: int
    sampled_attempts: int
    sample_limit: int
    sample_truncated: bool
    total_members: int
    page: int
    page_size: int
    members: tuple[MemberSummary, ...]
    series: tuple[TeamSeries, ...]
    comparisons: tuple[PeerComparison, ...]
    scenarios: tuple[ScenarioAnalytics, ...]
    assignments: tuple[AssignmentView, ...]
    total_assignments: int
    assignment_page: int
    versions: tuple[AssignmentVersion, ...]
    versions_truncated: bool


@dataclass(frozen=True, slots=True)
class SdrDetail:
    member: TeamMember
    dashboard: SdrDashboard
