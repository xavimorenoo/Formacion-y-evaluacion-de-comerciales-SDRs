"""Post-call read model. Deliberately omits snapshots, prompts and private rules."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.coaching.domain.models import CoachResolution, CoachTrigger
from app.evaluations.domain.models import EvaluationResult
from app.simulations.domain.models import EventType, Outcome, SimulationReplay, Speaker
from app.voice.domain.timings import VoiceStatistics


@dataclass(frozen=True, slots=True)
class ReportAnnotation:
    label: str
    source: str
    accepted: bool
    start: int | None = None
    end: int | None = None
    quote: str | None = None
    confidence: int | None = None


@dataclass(frozen=True, slots=True)
class ReportTurn:
    id: UUID
    turn_index: int
    speaker: Speaker
    text: str
    active_seconds: int
    annotations: tuple[ReportAnnotation, ...]


@dataclass(frozen=True, slots=True)
class ReportEvent:
    id: UUID
    sequence: int
    event_type: EventType
    active_seconds: int
    turn_id: UUID | None
    label: str


@dataclass(frozen=True, slots=True)
class StatePoint:
    turn_index: int
    turn_id: UUID | None
    active_seconds: int
    interest: int
    trust: int


@dataclass(frozen=True, slots=True)
class ReportCoach:
    id: UUID
    turn_id: UUID
    trigger: CoachTrigger
    explanation: str
    recommendation: str
    quote: str
    resolution: CoachResolution | None


@dataclass(frozen=True, slots=True)
class ReportEvaluation:
    id: UUID
    status: str
    attempts: int
    error_code: str | None
    result: EvaluationResult | None


@dataclass(frozen=True, slots=True)
class PostCallReport:
    simulation_id: UUID
    organization_id: UUID
    branch_id: UUID
    scenario_title: str
    scenario_version: int
    company_name: str
    prospect_name: str
    pain_hypothesis: str
    started_at: datetime
    ended_at: datetime
    outcome: Outcome
    turns: tuple[ReportTurn, ...]
    timeline: tuple[ReportEvent, ...]
    state_points: tuple[StatePoint, ...]
    coach: tuple[ReportCoach, ...]
    discarded_turn_count: int
    discarded_coach_count: int
    evaluation: ReportEvaluation | None
    voice_statistics: VoiceStatistics | None = None
    scenario_version_id: UUID | None = None


def state_points(replay: SimulationReplay) -> tuple[StatePoint, ...]:
    """One confirmed state per effective turn, including the initial state."""
    turns = {turn.turn_index: turn.id for turn in replay.turns}
    points: dict[int, StatePoint] = {}
    for snapshot in sorted(replay.snapshots, key=lambda item: item.revision):
        points[snapshot.turn_index] = StatePoint(
            snapshot.turn_index,
            turns.get(snapshot.turn_index),
            snapshot.state.active_seconds,
            snapshot.state.interest,
            snapshot.state.trust,
        )
    return tuple(points[index] for index in sorted(points))
