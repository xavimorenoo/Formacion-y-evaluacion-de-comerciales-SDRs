"""Immutable values for deterministic simulations and replay."""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.coaching.domain.models import CoachIntervention, CoachMode
from app.prospects.domain.models import PersonaProfile
from app.scenarios.domain.models import PublicBrief
from app.shared.errors import InvalidInput

SIMULATION_ENGINE_VERSION = 1


class SimulationStatus(StrEnum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    PAUSED_ERROR = "PAUSED_ERROR"
    PAUSED_COACH = "PAUSED_COACH"
    ENDED = "ENDED"


class Outcome(StrEnum):
    MEETING_BOOKED = "MEETING_BOOKED"
    QUALIFIED_MEETING_BOOKED = "QUALIFIED_MEETING_BOOKED"
    LOST = "LOST"
    INCOMPLETE = "INCOMPLETE"


class LossReason(StrEnum):
    BAD_OPENER = "BAD_OPENER"
    NO_INTEREST = "NO_INTEREST"
    EMAIL_BRUSH_OFF = "EMAIL_BRUSH_OFF"
    EXISTING_PROVIDER = "EXISTING_PROVIDER"
    TRUST_LOST = "TRUST_LOST"
    TIME_EXPIRED = "TIME_EXPIRED"
    HANG_UP = "HANG_UP"
    NO_SHOW_MEETING = "NO_SHOW_MEETING"
    OTHER = "OTHER"


class Speaker(StrEnum):
    SDR = "SDR"
    PROSPECT = "PROSPECT"


class QuestionKind(StrEnum):
    NONE = "NONE"
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    UNKNOWN = "UNKNOWN"


class QuestionQuality(StrEnum):
    UNKNOWN = "UNKNOWN"
    FOCUSED = "FOCUSED"
    VAGUE = "VAGUE"
    LEADING = "LEADING"
    MULTIPLE = "MULTIPLE"


class EvidenceKind(StrEnum):
    QUESTION = "QUESTION"
    PITCH = "PITCH"
    MEETING = "MEETING"
    PAIN = "PAIN"
    QUALITY = "QUALITY"
    MONOLOGUE = "MONOLOGUE"
    FACT_CANDIDATE = "FACT_CANDIDATE"
    OBJECTION_HANDLING = "OBJECTION_HANDLING"


class ProspectAct(StrEnum):
    RESPOND = "RESPOND"
    SILENCE = "SILENCE"
    INTERRUPT = "INTERRUPT"
    ASK_IDENTITY = "ASK_IDENTITY"
    ASK_PHONE_SOURCE = "ASK_PHONE_SOURCE"
    BUSY = "BUSY"
    REQUEST_EMAIL = "REQUEST_EMAIL"
    REJECT_MEETING = "REJECT_MEETING"
    ACCEPT_MEETING = "ACCEPT_MEETING"
    HANG_UP = "HANG_UP"


class FactProvenance(StrEnum):
    PUBLIC = "PUBLIC"
    DISCOVERED_BY_QUESTION = "DISCOVERED_BY_QUESTION"
    VOLUNTEERED_BY_PROSPECT = "VOLUNTEERED_BY_PROSPECT"


class PainSpeaker(StrEnum):
    SDR = "SDR"
    PROSPECT = "PROSPECT"
    SHARED_AMBIGUOUS = "SHARED_AMBIGUOUS"


class EventType(StrEnum):
    SIMULATION_STARTED = "SimulationStarted"
    USER_TURN_RECEIVED = "UserTurnReceived"
    PROSPECT_TURN_GENERATED = "ProspectTurnGenerated"
    PROSPECT_PLAYBACK_INTERRUPTED = "ProspectPlaybackInterrupted"
    FACT_UNLOCKED = "FactUnlocked"
    FACT_DISCOVERED = "FactDiscovered"
    FACT_VOLUNTEERED = "FactVolunteered"
    STATE_CHANGED = "StateChanged"
    OBJECTION_TRIGGERED = "ObjectionTriggered"
    OBJECTION_RESOLVED = "ObjectionResolved"
    POINT_OF_NO_RETURN_REACHED = "PointOfNoReturnReached"
    MEETING_REQUESTED = "MeetingRequested"
    MEETING_ACCEPTED = "MeetingAccepted"
    MEETING_REJECTED = "MeetingRejected"
    SIMULATION_ENDED = "SimulationEnded"
    TURN_ANALYZED = "TurnAnalyzed"
    ANALYSIS_EVIDENCE = "AnalysisEvidence"
    COACH_INTERVENED = "CoachIntervened"
    COACH_RESUMED = "CoachResumed"
    COACH_MODE_CHANGED = "CoachModeChanged"
    REWIND_REQUESTED = "RewindRequested"
    REWIND_APPLIED = "RewindApplied"


class BranchStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"
    DISCARDED = "DISCARDED"


class CommandStatus(StrEnum):
    COMPLETED = "COMPLETED"


type EventScalar = str | int | bool | None


def _aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidInput(f"{label} debe incluir zona horaria.")


def _bounded(value: int, label: str) -> None:
    if not 0 <= value <= 100:
        raise InvalidInput(f"{label} debe estar entre 0 y 100.")


@dataclass(frozen=True, slots=True)
class KnownFact:
    key: str
    provenance: FactProvenance
    revealed_turn: int

    def __post_init__(self) -> None:
        if not self.key or self.revealed_turn < 0:
            raise InvalidInput("El conocimiento de un fact no es válido.")


@dataclass(frozen=True, slots=True)
class ProspectState:
    interest: int
    trust: int
    patience: int
    irritation: int
    engagement: int
    active_seconds: int = 0
    consecutive_closed_questions: int = 0
    turns_without_question: int = 0
    eligible_fact_keys: tuple[str, ...] = ()
    known_facts: tuple[KnownFact, ...] = ()
    active_objections: tuple[str, ...] = ()
    resolved_objections: tuple[str, ...] = ()
    current_errors: tuple[str, ...] = ()
    pain_speaker: PainSpeaker | None = None

    def __post_init__(self) -> None:
        for value, label in (
            (self.interest, "El interés"),
            (self.trust, "La confianza"),
            (self.patience, "La paciencia"),
            (self.irritation, "La irritación"),
            (self.engagement, "El engagement"),
        ):
            _bounded(value, label)
        if (
            min(
                self.active_seconds,
                self.consecutive_closed_questions,
                self.turns_without_question,
            )
            < 0
        ):
            raise InvalidInput("Los contadores de simulación no pueden ser negativos.")
        for values, label in (
            (self.eligible_fact_keys, "facts elegibles"),
            (tuple(item.key for item in self.known_facts), "facts conocidos"),
            (self.active_objections, "objeciones activas"),
            (self.resolved_objections, "objeciones resueltas"),
            (self.current_errors, "errores"),
        ):
            if len(values) != len(set(values)):
                raise InvalidInput(f"No puede haber duplicados en {label}.")


@dataclass(frozen=True, slots=True)
class PointOfNoReturn:
    turn_index: int
    event_sequence: int
    occurred_at: datetime
    cause: str
    rule_code: str

    def __post_init__(self) -> None:
        if self.turn_index < 1 or self.event_sequence < 1 or not self.cause or not self.rule_code:
            raise InvalidInput("El punto de no retorno no es válido.")
        _aware(self.occurred_at, "La fecha del punto de no retorno")


@dataclass(frozen=True, slots=True)
class Simulation:
    id: UUID
    organization_id: UUID
    scenario_version_id: UUID
    participant_membership_id: UUID
    active_branch_id: UUID
    status: SimulationStatus
    state: ProspectState
    revision: int
    turn_index: int
    event_sequence: int
    seed: int
    pain_hypothesis: str
    started_at: datetime
    ended_at: datetime | None = None
    outcome: Outcome | None = None
    loss_reason: LossReason | None = None
    point_of_no_return: PointOfNoReturn | None = None
    engine_version: int = SIMULATION_ENGINE_VERSION
    excluded_seconds: float = 0
    clock_paused_at: datetime | None = None
    clock_pause_until: datetime | None = None
    coach_mode: CoachMode = CoachMode.OFF
    coach_pause_started_at: datetime | None = None
    coach_intervention_id: UUID | None = None
    practice_seconds: int = 0
    rewind_count: int = 0

    def __post_init__(self) -> None:
        if self.revision < 1 or self.turn_index < 0 or self.event_sequence < 0:
            raise InvalidInput("La revisión y secuencias de simulación no son válidas.")
        if self.engine_version != SIMULATION_ENGINE_VERSION:
            raise InvalidInput("La versión del motor no está soportada.")
        if self.pain_hypothesis != self.pain_hypothesis.strip() or len(self.pain_hypothesis) > 2000:
            raise InvalidInput("La hipótesis de pain no es válida.")
        _aware(self.started_at, "La fecha de inicio")
        if self.excluded_seconds < 0:
            raise InvalidInput("La pausa técnica no puede ser negativa.")
        if min(self.practice_seconds, self.rewind_count) < 0:
            raise InvalidInput("Los contadores de práctica no pueden ser negativos.")
        if (self.coach_pause_started_at is None) != (self.coach_intervention_id is None):
            raise InvalidInput("La pausa del coach necesita su intervención.")
        if self.coach_pause_started_at is not None:
            _aware(self.coach_pause_started_at, "La fecha de pausa del coach")
            if self.coach_mode is not CoachMode.ON or self.status not in {
                SimulationStatus.PAUSED_COACH,
                SimulationStatus.ENDED,
            }:
                raise InvalidInput("La pausa del coach no corresponde al estado de la llamada.")
        if self.status is SimulationStatus.PAUSED_COACH and self.coach_intervention_id is None:
            raise InvalidInput("Una llamada pausada necesita su intervención.")
        if self.ended_at is not None:
            _aware(self.ended_at, "La fecha de fin")
        if self.status is SimulationStatus.ENDED:
            if self.ended_at is None or self.outcome is None:
                raise InvalidInput("Una simulación finalizada necesita fecha y desenlace.")
        elif self.ended_at is not None or self.outcome is not None or self.loss_reason is not None:
            raise InvalidInput("Una simulación activa no puede tener desenlace final.")
        if self.outcome is Outcome.LOST and self.loss_reason is None:
            raise InvalidInput("Una llamada perdida necesita un motivo.")
        if self.outcome is not Outcome.LOST and self.loss_reason is not None:
            raise InvalidInput("Solo una llamada perdida puede tener motivo de pérdida.")


@dataclass(frozen=True, slots=True)
class SimulationBranch:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    status: BranchStatus
    created_at: datetime
    parent_branch_id: UUID | None = None
    fork_snapshot_id: UUID | None = None
    inherited_turn_index: int = 0
    inherited_event_sequence: int = 0

    def __post_init__(self) -> None:
        _aware(self.created_at, "La fecha de la rama")
        if (self.parent_branch_id is None) != (self.fork_snapshot_id is None):
            raise InvalidInput("La rama necesita padre y snapshot de origen juntos.")
        if min(self.inherited_turn_index, self.inherited_event_sequence) < 0:
            raise InvalidInput("El prefijo de rama no es válido.")


@dataclass(frozen=True, slots=True)
class SimulationTurn:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    branch_id: UUID
    command_id: UUID | None
    turn_index: int
    speaker: Speaker
    text: str
    active_seconds: int
    created_at: datetime

    def __post_init__(self) -> None:
        if self.turn_index < 1 or self.active_seconds < 0 or len(self.text) > 12000:
            raise InvalidInput("El turno de simulación no es válido.")
        if not self.text and self.speaker is not Speaker.PROSPECT:
            raise InvalidInput("El turno del SDR no puede estar vacío.")
        _aware(self.created_at, "La fecha del turno")


@dataclass(frozen=True, slots=True)
class SimulationEvent:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    branch_id: UUID
    sequence: int
    event_type: EventType
    occurred_at: datetime
    active_seconds: int
    turn_id: UUID | None = None
    details: tuple[tuple[str, EventScalar], ...] = ()
    schema_version: int = 1

    def __post_init__(self) -> None:
        if self.sequence < 1 or self.active_seconds < 0 or self.schema_version != 1:
            raise InvalidInput("El evento de simulación no es válido.")
        if len({key for key, _ in self.details}) != len(self.details):
            raise InvalidInput("Los detalles del evento no pueden repetir claves.")
        _aware(self.occurred_at, "La fecha del evento")


@dataclass(frozen=True, slots=True)
class SimulationSnapshot:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    branch_id: UUID
    command_id: UUID | None
    revision: int
    turn_index: int
    event_sequence: int
    status: SimulationStatus
    state: ProspectState
    outcome: Outcome | None
    loss_reason: LossReason | None
    point_of_no_return: PointOfNoReturn | None
    created_at: datetime
    state_hash: str = field(init=False)
    schema_version: int = 1

    def __post_init__(self) -> None:
        if self.revision < 1 or min(self.turn_index, self.event_sequence) < 0:
            raise InvalidInput("El snapshot de simulación no es válido.")
        if self.schema_version != 1:
            raise InvalidInput("La versión del snapshot no está soportada.")
        _aware(self.created_at, "La fecha del snapshot")
        object.__setattr__(self, "state_hash", _snapshot_hash(self))


@dataclass(frozen=True, slots=True)
class DiscoveredFact:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    branch_id: UUID
    scenario_version_id: UUID
    fact_id: UUID
    fact_key: str
    prospect_turn_id: UUID
    question_turn_id: UUID | None
    provenance: FactProvenance
    pain_speaker: PainSpeaker | None
    created_at: datetime

    def __post_init__(self) -> None:
        if self.provenance is FactProvenance.DISCOVERED_BY_QUESTION:
            if self.question_turn_id is None:
                raise InvalidInput("Un fact descubierto necesita el turno de la pregunta.")
        elif self.question_turn_id is not None:
            raise InvalidInput("Solo un fact descubierto puede referenciar una pregunta.")
        _aware(self.created_at, "La fecha de descubrimiento")


@dataclass(frozen=True, slots=True)
class TurnEvidence:
    kind: EvidenceKind
    start: int
    end: int
    quote: str
    source: str
    confidence: int
    value: str | None = None
    accepted: bool = True

    def __post_init__(self) -> None:
        if (
            not 0 <= self.start < self.end <= 12000
            or not self.quote
            or len(self.quote) > 2000
            or self.end - self.start != len(self.quote)
            or not 0 <= self.confidence <= 100
            or self.source not in {"rule", "semantic", "sealed"}
            or (self.value is not None and len(self.value) > 80)
        ):
            raise InvalidInput("La evidencia del turno no es válida.")


@dataclass(frozen=True, slots=True)
class TurnObservation:
    question_kind: QuestionKind = QuestionKind.NONE
    relevant_fact_keys: tuple[str, ...] = ()
    pitch_attempted: bool = False
    meeting_requested: bool = False
    addressed_objection: str | None = None
    error_codes: tuple[str, ...] = ()
    pain_speaker: PainSpeaker | None = None
    elapsed_seconds: int = 0
    question_quality: QuestionQuality = QuestionQuality.UNKNOWN
    word_count: int = 0
    monologue: bool = False
    evidence: tuple[TurnEvidence, ...] = ()
    analysis_metadata: tuple[tuple[str, EventScalar], ...] = ()

    def __post_init__(self) -> None:
        if self.elapsed_seconds < 0 or self.elapsed_seconds > 3600:
            raise InvalidInput("El tiempo del turno no es válido.")
        for values, label in (
            (self.relevant_fact_keys, "facts relevantes"),
            (self.error_codes, "errores observados"),
        ):
            if len(values) != len(set(values)) or any(not item for item in values):
                raise InvalidInput(f"Los {label} no son válidos.")
        if self.question_kind is QuestionKind.NONE and self.relevant_fact_keys:
            raise InvalidInput("Un turno sin pregunta no puede declarar facts relevantes.")
        if self.word_count < 0 or len(self.evidence) > 64:
            raise InvalidInput("Los límites de análisis del turno no son válidos.")


@dataclass(frozen=True, slots=True)
class AvailableFact:
    id: UUID
    key: str
    name: str
    description: str
    is_public: bool = False


@dataclass(frozen=True, slots=True)
class ConversationMessage:
    speaker: Speaker
    text: str


@dataclass(frozen=True, slots=True)
class FactTopic:
    key: str
    name: str


@dataclass(frozen=True, slots=True)
class ObjectionTopic:
    code: str
    statement: str
    allowed_responses: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AnalysisContext:
    speaker: Speaker = Speaker.SDR
    fact_topics: tuple[FactTopic, ...] = ()
    objections: tuple[ObjectionTopic, ...] = ()
    conversation: tuple[ConversationMessage, ...] = ()
    reference: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class ProspectContext:
    public_brief: PublicBrief
    persona: PersonaProfile
    state: ProspectState
    available_facts: tuple[AvailableFact, ...]
    active_objections: tuple[str, ...]
    meeting_requested: bool
    seed: int
    conversation: tuple[ConversationMessage, ...] = ()
    reference: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class TurnLease:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    command_id: UUID
    input_hash: str
    expected_revision: int
    started_at: datetime
    expires_at: datetime


def active_elapsed(simulation: Simulation, now: datetime) -> float:
    # A terminal call's clock stays at its closing instant, including after coaching.
    now = simulation.ended_at or now
    paused = simulation.excluded_seconds
    if simulation.clock_paused_at is not None and simulation.clock_pause_until is not None:
        paused += max(
            0, (min(now, simulation.clock_pause_until) - simulation.clock_paused_at).total_seconds()
        )
    if simulation.coach_pause_started_at is not None:
        paused += max(0, (now - simulation.coach_pause_started_at).total_seconds())
    return max(0, (now - simulation.started_at).total_seconds() - paused)


@dataclass(frozen=True, slots=True)
class ProspectPlan:
    text: str
    act: ProspectAct = ProspectAct.RESPOND
    reveal_fact_keys: tuple[str, ...] = ()
    observation: TurnObservation | None = None

    def __post_init__(self) -> None:
        if len(self.text) > 12000 or (not self.text and self.act is not ProspectAct.SILENCE):
            raise InvalidInput("El plan del prospecto necesita una respuesta válida.")
        if len(self.reveal_fact_keys) != len(set(self.reveal_fact_keys)):
            raise InvalidInput("El plan del prospecto repite facts.")


@dataclass(frozen=True, slots=True)
class PendingTurn:
    simulation: Simulation
    scenario_version_id: UUID
    command_id: UUID
    observation: TurnObservation
    snapshot: SimulationSnapshot
    sdr_turn: SimulationTurn
    state: ProspectState
    events: tuple[SimulationEvent, ...]
    prospect_context: ProspectContext


@dataclass(frozen=True, slots=True)
class SimulationStart:
    simulation: Simulation
    branch: SimulationBranch
    snapshot: SimulationSnapshot
    events: tuple[SimulationEvent, ...]


@dataclass(frozen=True, slots=True)
class SimulationStep:
    simulation: Simulation
    snapshot: SimulationSnapshot
    turns: tuple[SimulationTurn, ...]
    events: tuple[SimulationEvent, ...]
    discovered_facts: tuple[DiscoveredFact, ...]
    intervention: CoachIntervention | None = None


@dataclass(frozen=True, slots=True)
class SimulationEnd:
    simulation: Simulation
    snapshot: SimulationSnapshot
    events: tuple[SimulationEvent, ...]


@dataclass(frozen=True, slots=True)
class TurnReceipt:
    simulation_id: UUID
    command_id: UUID
    revision: int
    status: SimulationStatus
    prospect_text: str
    prospect_act: ProspectAct
    outcome: Outcome | None
    loss_reason: LossReason | None


@dataclass(frozen=True, slots=True)
class StoredCommand:
    client_command_id: UUID
    input_hash: str
    status: CommandStatus
    receipt: TurnReceipt


@dataclass(frozen=True, slots=True)
class SimulationReplay:
    simulation: Simulation
    turns: tuple[SimulationTurn, ...]
    events: tuple[SimulationEvent, ...]
    snapshots: tuple[SimulationSnapshot, ...]
    discovered_facts: tuple[DiscoveredFact, ...]
    branches: tuple[SimulationBranch, ...] = ()
    interventions: tuple[CoachIntervention, ...] = ()


def command_hash(expected_revision: int, text: str) -> str:
    canonical = json.dumps(
        {"expected_revision": expected_revision, "text": text},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _snapshot_hash(snapshot: SimulationSnapshot) -> str:
    point_value = snapshot.point_of_no_return
    point = asdict(point_value) if point_value else None
    if point_value is not None and point is not None:
        point["occurred_at"] = point_value.occurred_at.isoformat()
    content = {
        "revision": snapshot.revision,
        "turn_index": snapshot.turn_index,
        "event_sequence": snapshot.event_sequence,
        "status": snapshot.status.value,
        "state": _state_for_hash(snapshot.state),
        "outcome": snapshot.outcome.value if snapshot.outcome else None,
        "loss_reason": snapshot.loss_reason.value if snapshot.loss_reason else None,
        "point_of_no_return": point,
        "schema_version": snapshot.schema_version,
    }
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _state_for_hash(state: ProspectState) -> dict[str, object]:
    return {
        "interest": state.interest,
        "trust": state.trust,
        "patience": state.patience,
        "irritation": state.irritation,
        "engagement": state.engagement,
        "active_seconds": state.active_seconds,
        "consecutive_closed_questions": state.consecutive_closed_questions,
        "turns_without_question": state.turns_without_question,
        "eligible_fact_keys": list(state.eligible_fact_keys),
        "known_facts": [
            {
                "key": item.key,
                "provenance": item.provenance.value,
                "revealed_turn": item.revealed_turn,
            }
            for item in state.known_facts
        ],
        "active_objections": list(state.active_objections),
        "resolved_objections": list(state.resolved_objections),
        "current_errors": list(state.current_errors),
        "pain_speaker": state.pain_speaker.value if state.pain_speaker else None,
    }
