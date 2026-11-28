"""Explainable policy and complete snapshot restoration without providers or persistence."""

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID, uuid4

from app.coaching.domain.claims import unverified_assertion
from app.coaching.domain.models import (
    CoachAction,
    CoachCommand,
    CoachIntervention,
    CoachMode,
    CoachResolution,
    CoachTrigger,
)
from app.scenarios.domain.models import ScenarioVersion
from app.shared.errors import Conflict, InvalidInput
from app.simulations.domain.models import (
    BranchStatus,
    EventType,
    LossReason,
    PainSpeaker,
    QuestionKind,
    Simulation,
    SimulationBranch,
    SimulationEvent,
    SimulationSnapshot,
    SimulationStatus,
    SimulationStep,
    TurnObservation,
)

_MESSAGES = {
    CoachTrigger.PREMATURE_PITCH: (
        "Has presentado una solución antes de escuchar un problema expresado por el prospecto.",
        "Comprende su situación y dificultades antes de presentar valor.",
    ),
    CoachTrigger.PREMATURE_MEETING: (
        "Has propuesto una reunión antes de escuchar un problema expresado por el prospecto.",
        "Explora qué necesita resolver y por qué merecería dedicar tiempo a otra conversación.",
    ),
    CoachTrigger.CLOSED_STREAK: (
        "Has encadenado tres o más preguntas cerradas.",
        "Deja espacio para que el prospecto explique su experiencia con sus propias palabras.",
    ),
    CoachTrigger.NO_QUESTIONS: (
        "Llevas tres o más turnos sin hacer una pregunta.",
        "Vuelve a escuchar y comprueba qué has entendido antes de seguir hablando.",
    ),
    CoachTrigger.MONOLOGUE: (
        "Tu turno contiene al menos 120 palabras sin ceder la palabra.",
        "Reduce el mensaje y deja una oportunidad clara para que el prospecto participe.",
    ),
    CoachTrigger.INTEREST_DROP: (
        "Este turno ha reducido de forma brusca el interés en la conversación.",
        "Revisa tu enfoque y comprueba si has conectado con lo que el prospecto necesita.",
    ),
    CoachTrigger.UNSUPPORTED_CLAIM: (
        "Has dado por confirmada información que aún no has contrastado con el prospecto.",
        "Separa lo que sabes de lo que supones y pide confirmación antes de afirmarlo.",
    ),
    CoachTrigger.MISATTRIBUTED_PAIN: (
        "Has atribuido una dificultad al prospecto antes de que la haya expresado.",
        "Contrasta tu hipótesis sin sugerir la respuesta y escucha cómo describe la dificultad.",
    ),
}


def intervene(
    step: SimulationStep,
    observation: TurnObservation,
    before: Simulation,
    now: datetime,
    version: ScenarioVersion | None = None,
) -> SimulationStep:
    current = step.simulation
    if current.coach_mode is CoachMode.OFF or current.loss_reason is LossReason.TIME_EXPIRED:
        return step
    trigger = _trigger(observation, before, current)
    if version is not None and unverified_assertion(
        step.turns[0].text, observation, before, version
    ):
        trigger = CoachTrigger.UNSUPPORTED_CLAIM
    if trigger is None:
        return step
    explanation, recommendation = _MESSAGES[trigger]
    intervention = CoachIntervention(
        uuid4(),
        current.organization_id,
        current.id,
        current.active_branch_id,
        step.turns[0].id,
        step.snapshot.id,
        trigger,
        explanation,
        recommendation,
        step.turns[0].text[:400],
        now,
    )
    sequence = current.event_sequence + 1
    event = SimulationEvent(
        uuid4(),
        current.organization_id,
        current.id,
        current.active_branch_id,
        sequence,
        EventType.COACH_INTERVENED,
        now,
        current.state.active_seconds,
        step.turns[0].id,
        (
            ("intervention_id", str(intervention.id)),
            ("trigger", trigger.value),
            ("rules_version", intervention.rules_version),
            ("snapshot_id", str(step.snapshot.id)),
        ),
    )
    paused = replace(
        current,
        status=SimulationStatus.PAUSED_COACH
        if current.status is SimulationStatus.RUNNING
        else current.status,
        coach_pause_started_at=now,
        coach_intervention_id=intervention.id,
        event_sequence=sequence,
    )
    return replace(step, simulation=paused, events=(*step.events, event), intervention=intervention)


def _trigger(
    observation: TurnObservation, before: Simulation, after: Simulation
) -> CoachTrigger | None:
    pain_known = before.state.pain_speaker is PainSpeaker.PROSPECT
    candidates = (
        ("unsupported_claim" in observation.error_codes, CoachTrigger.UNSUPPORTED_CLAIM),
        (
            not pain_known
            and (
                observation.pain_speaker is PainSpeaker.SDR
                or "misattributed_pain" in observation.error_codes
            ),
            CoachTrigger.MISATTRIBUTED_PAIN,
        ),
        (observation.pitch_attempted and not pain_known, CoachTrigger.PREMATURE_PITCH),
        (observation.meeting_requested and not pain_known, CoachTrigger.PREMATURE_MEETING),
        (
            observation.question_kind is QuestionKind.CLOSED
            and after.state.consecutive_closed_questions >= 3,
            CoachTrigger.CLOSED_STREAK,
        ),
        (
            observation.question_kind is QuestionKind.NONE
            and after.state.turns_without_question >= 3,
            CoachTrigger.NO_QUESTIONS,
        ),
        (observation.monologue, CoachTrigger.MONOLOGUE),
        (before.state.interest - after.state.interest >= 15, CoachTrigger.INTEREST_DROP),
    )
    return next((trigger for matches, trigger in candidates if matches), None)


@dataclass(frozen=True, slots=True)
class CoachingChange:
    simulation: Simulation
    events: tuple[SimulationEvent, ...]
    command: CoachCommand
    resolved_intervention: CoachIntervention | None = None
    branch: SimulationBranch | None = None
    archive_snapshot: SimulationSnapshot | None = None


def change_mode(
    current: Simulation, mode: CoachMode, command_id: UUID, digest: str, now: datetime
) -> CoachingChange:
    if current.coach_intervention_id is not None or current.status is not SimulationStatus.RUNNING:
        raise Conflict("Resuelve la intervención antes de cambiar el modo.")
    updated = replace(
        current,
        coach_mode=mode,
        revision=current.revision + 1,
        event_sequence=current.event_sequence + 1,
    )
    event = _event(updated, EventType.COACH_MODE_CHANGED, now, (("mode", mode.value),))
    return CoachingChange(
        updated, (event,), _command(updated, command_id, digest, CoachAction.MODE)
    )


def resume(
    current: Simulation,
    intervention: CoachIntervention,
    command_id: UUID,
    digest: str,
    now: datetime,
    mode: CoachMode | None = None,
) -> CoachingChange:
    _paused(current, intervention)
    assert current.coach_pause_started_at is not None
    updated = replace(
        current,
        status=SimulationStatus.RUNNING
        if current.status is SimulationStatus.PAUSED_COACH
        else current.status,
        coach_mode=mode or current.coach_mode,
        coach_pause_started_at=None,
        coach_intervention_id=None,
        excluded_seconds=current.excluded_seconds
        + (
            max(0, (now - current.coach_pause_started_at).total_seconds())
            if current.status is SimulationStatus.PAUSED_COACH
            else 0
        ),
        revision=current.revision + 1,
        event_sequence=current.event_sequence + 1,
    )
    resolution = CoachResolution.MODE_OFF if mode is CoachMode.OFF else CoachResolution.CONTINUE
    resolved = replace(intervention, resolved_at=now, resolution=resolution)
    event = _event(
        updated,
        EventType.COACH_RESUMED,
        now,
        (("intervention_id", str(intervention.id)), ("resolution", resolution.value)),
    )
    return CoachingChange(
        updated,
        (event,),
        _command(updated, command_id, digest, CoachAction.MODE if mode else CoachAction.CONTINUE),
        resolved,
    )


def rewind(
    current: Simulation,
    intervention: CoachIntervention,
    snapshot: SimulationSnapshot,
    command_id: UUID,
    digest: str,
    now: datetime,
) -> CoachingChange:
    _paused(current, intervention)
    if (
        snapshot.id != intervention.snapshot_id
        or snapshot.branch_id != current.active_branch_id
        or snapshot.organization_id != current.organization_id
        or snapshot.simulation_id != current.id
        or snapshot.status is not SimulationStatus.RUNNING
        or snapshot.turn_index >= current.turn_index
    ):
        raise InvalidInput("El snapshot no es el punto de reintento autorizado.")
    branch = SimulationBranch(
        uuid4(),
        current.organization_id,
        current.id,
        BranchStatus.ACTIVE,
        now,
        current.active_branch_id,
        snapshot.id,
        snapshot.turn_index,
        snapshot.event_sequence,
    )
    updated = replace(
        current,
        active_branch_id=branch.id,
        status=snapshot.status,
        state=snapshot.state,
        outcome=snapshot.outcome,
        loss_reason=snapshot.loss_reason,
        point_of_no_return=snapshot.point_of_no_return,
        ended_at=None,
        turn_index=snapshot.turn_index,
        revision=current.revision + 1,
        event_sequence=current.event_sequence + 2,
        excluded_seconds=max(
            0, (now - current.started_at).total_seconds() - snapshot.state.active_seconds
        ),
        coach_pause_started_at=None,
        coach_intervention_id=None,
        clock_paused_at=None,
        clock_pause_until=None,
        rewind_count=current.rewind_count + 1,
    )
    archive = SimulationSnapshot(
        uuid4(),
        current.organization_id,
        current.id,
        current.active_branch_id,
        None,
        current.revision,
        current.turn_index,
        current.event_sequence,
        current.status,
        current.state,
        current.outcome,
        current.loss_reason,
        current.point_of_no_return,
        now,
    )
    requested = _event(
        current,
        EventType.REWIND_REQUESTED,
        now,
        (("snapshot_id", str(snapshot.id)), ("intervention_id", str(intervention.id))),
        sequence=current.event_sequence + 1,
    )
    applied = _event(
        updated,
        EventType.REWIND_APPLIED,
        now,
        (
            ("parent_branch_id", str(current.active_branch_id)),
            ("snapshot_id", str(snapshot.id)),
            ("rewind_count", updated.rewind_count),
        ),
    )
    resolved = replace(intervention, resolved_at=now, resolution=CoachResolution.REWIND)
    return CoachingChange(
        updated,
        (requested, applied),
        _command(updated, command_id, digest, CoachAction.REWIND),
        resolved,
        branch,
        archive,
    )


def _paused(current: Simulation, intervention: CoachIntervention) -> None:
    if (
        current.coach_mode is not CoachMode.ON
        or current.coach_intervention_id != intervention.id
        or current.coach_pause_started_at is None
        or intervention.resolved_at is not None
        or intervention.organization_id != current.organization_id
        or intervention.simulation_id != current.id
        or intervention.branch_id != current.active_branch_id
    ):
        raise Conflict("La intervención ya no está pendiente en esta rama.")


def _command(
    current: Simulation, identifier: UUID, digest: str, action: CoachAction
) -> CoachCommand:
    return CoachCommand(identifier, digest, current.revision, current.active_branch_id, action)


def _event(
    current: Simulation,
    kind: EventType,
    now: datetime,
    details: tuple[tuple[str, str | int | bool | None], ...],
    sequence: int | None = None,
) -> SimulationEvent:
    return SimulationEvent(
        uuid4(),
        current.organization_id,
        current.id,
        current.active_branch_id,
        sequence or current.event_sequence,
        kind,
        now,
        current.state.active_seconds,
        details=details,
    )
