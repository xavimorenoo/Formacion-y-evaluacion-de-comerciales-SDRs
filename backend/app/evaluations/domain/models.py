from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from app.scenarios.domain.models import SpinLayer
from app.shared.errors import InvalidInput
from app.simulations.domain.models import FactProvenance, LossReason, Outcome, PainSpeaker, Speaker

RUBRIC_VERSION = 1


class Criterion(StrEnum):
    OPENING = "OPENING"
    QUESTION_QUALITY = "QUESTION_QUALITY"
    REFORMULATION = "REFORMULATION"
    DEPTH = "DEPTH"
    LISTENING = "LISTENING"
    OBJECTION_HANDLING = "OBJECTION_HANDLING"
    PAIN_FORMULATION = "PAIN_FORMULATION"


class Grade(StrEnum):
    NEEDS_WORK = "NEEDS_WORK"
    ADEQUATE = "ADEQUATE"
    STRONG = "STRONG"


@dataclass(frozen=True, slots=True)
class Citation:
    turn_id: UUID
    turn_index: int
    speaker: Speaker
    start: int
    end: int
    quote: str


@dataclass(frozen=True, slots=True)
class Feedback:
    criterion: Criterion
    grade: Grade
    explanation: str
    confidence: int
    citations: tuple[Citation, ...]
    accepted: bool
    rejection_reason: str | None = None


@dataclass(frozen=True, slots=True)
class SemanticEvaluation:
    status: str
    feedback: tuple[Feedback, ...] = ()
    provider: str | None = None
    model: str | None = None
    prompt_name: str | None = None
    prompt_version: int | None = None
    prompt_hash: str | None = None


@dataclass(frozen=True, slots=True)
class SpinScore:
    layer: SpinLayer
    possible_weight: int
    discovered_weight: int
    volunteered_weight: int
    score: float | None


@dataclass(frozen=True, slots=True)
class FactResult:
    key: str
    name: str
    description: str
    layer: SpinLayer
    weight: int
    provenance: FactProvenance
    prospect_turn_id: UUID
    question_turn_id: UUID | None
    pain_speaker: PainSpeaker | None


@dataclass(frozen=True, slots=True)
class MissedOpportunity:
    key: str
    name: str
    description: str
    layer: SpinLayer
    weight: int
    available_during_call: bool
    missing_at_close: tuple[str, ...]
    importance: str
    suggested_approach: str


@dataclass(frozen=True, slots=True)
class LossPoint:
    turn_id: UUID | None
    turn_index: int
    event_sequence: int
    occurred_at: str
    cause: str
    rule_code: str


@dataclass(frozen=True, slots=True)
class EvaluationMetrics:
    sdr_words: int
    prospect_words: int
    sdr_talk_percent: float | None
    prospect_talk_percent: float | None
    talk_ratio_basis: str
    open_questions: int
    closed_questions: int
    unknown_questions: int
    noise_question_turns: int
    noise_active_seconds: int
    active_seconds: int
    confirmed_turn_seconds: int
    practice_seconds: int
    rewind_count: int
    coach_interventions: int
    discarded_coach_interventions: int
    assisted: bool
    pain_speaker: PainSpeaker | None
    meeting_requested: int
    meeting_accepted: bool
    meeting_qualified: bool
    meeting_rejected: int
    outcome: Outcome
    loss_reason: LossReason | None
    point_of_no_return: LossPoint | None


@dataclass(frozen=True, slots=True)
class ScoreDimension:
    name: str
    score: float | None
    basis: str


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    rubric_version: int
    source_hash: str
    scenario_content_hash: str
    simulation_id: UUID
    branch_id: UUID
    final_revision: int
    overall: float
    spin: tuple[SpinScore, ...]
    dimensions: tuple[ScoreDimension, ...]
    facts: tuple[FactResult, ...]
    missed_opportunities: tuple[MissedOpportunity, ...]
    excluded_fact_keys: tuple[str, ...]
    metrics: EvaluationMetrics
    semantic: SemanticEvaluation

    def __post_init__(self) -> None:
        scores = [
            self.overall,
            *(item.score for item in self.spin),
            *(item.score for item in self.dimensions),
        ]
        if self.rubric_version != RUBRIC_VERSION or any(
            score is not None and not 0 <= score <= 100 for score in scores
        ):
            raise InvalidInput("La rúbrica o puntuación de evaluación no es válida.")
