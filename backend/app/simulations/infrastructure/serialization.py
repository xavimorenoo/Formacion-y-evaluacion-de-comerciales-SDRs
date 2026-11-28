"""Typed codecs between simulation domain values and PostgreSQL JSONB."""

from collections.abc import Mapping
from datetime import datetime
from typing import cast
from uuid import UUID

from app.coaching.domain.models import CoachMode
from app.shared.errors import Conflict
from app.simulations.domain.models import (
    BranchStatus,
    CommandStatus,
    DiscoveredFact,
    EventScalar,
    EventType,
    FactProvenance,
    KnownFact,
    LossReason,
    Outcome,
    PainSpeaker,
    PointOfNoReturn,
    ProspectAct,
    ProspectState,
    Simulation,
    SimulationBranch,
    SimulationEvent,
    SimulationSnapshot,
    SimulationStatus,
    SimulationTurn,
    Speaker,
    StoredCommand,
    TurnReceipt,
)


def state_to_data(state: ProspectState) -> dict[str, object]:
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


def state_from_data(value: object) -> ProspectState:
    data = _object(value, "estado")
    try:
        raw_known = data["known_facts"]
        if not isinstance(raw_known, list):
            raise TypeError
        known = tuple(
            KnownFact(
                str(_object(item, "fact conocido")["key"]),
                FactProvenance(str(_object(item, "fact conocido")["provenance"])),
                _integer(_object(item, "fact conocido")["revealed_turn"]),
            )
            for item in raw_known
        )
        pain = data.get("pain_speaker")
        return ProspectState(
            interest=_integer(data["interest"]),
            trust=_integer(data["trust"]),
            patience=_integer(data["patience"]),
            irritation=_integer(data["irritation"]),
            engagement=_integer(data["engagement"]),
            active_seconds=_integer(data["active_seconds"]),
            consecutive_closed_questions=_integer(data["consecutive_closed_questions"]),
            turns_without_question=_integer(data["turns_without_question"]),
            eligible_fact_keys=_strings(data["eligible_fact_keys"]),
            known_facts=known,
            active_objections=_strings(data["active_objections"]),
            resolved_objections=_strings(data["resolved_objections"]),
            current_errors=_strings(data["current_errors"]),
            pain_speaker=PainSpeaker(str(pain)) if pain is not None else None,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise Conflict("El estado persistido de la simulación no es válido.") from error


def point_to_data(point: PointOfNoReturn | None) -> dict[str, object] | None:
    if point is None:
        return None
    return {
        "turn_index": point.turn_index,
        "event_sequence": point.event_sequence,
        "occurred_at": point.occurred_at.isoformat(),
        "cause": point.cause,
        "rule_code": point.rule_code,
    }


def point_from_data(value: object) -> PointOfNoReturn | None:
    if value is None:
        return None
    data = _object(value, "punto de no retorno")
    try:
        return PointOfNoReturn(
            _integer(data["turn_index"]),
            _integer(data["event_sequence"]),
            datetime.fromisoformat(str(data["occurred_at"])),
            str(data["cause"]),
            str(data["rule_code"]),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise Conflict("El punto de no retorno persistido no es válido.") from error


def simulation_values(simulation: Simulation) -> dict[str, object]:
    return {
        "id": simulation.id,
        "organization_id": simulation.organization_id,
        "scenario_version_id": simulation.scenario_version_id,
        "participant_membership_id": simulation.participant_membership_id,
        "active_branch_id": simulation.active_branch_id,
        "status": simulation.status.value,
        "state": state_to_data(simulation.state),
        "revision": simulation.revision,
        "turn_index": simulation.turn_index,
        "event_sequence": simulation.event_sequence,
        "seed": simulation.seed,
        "pain_hypothesis": simulation.pain_hypothesis,
        "engine_version": simulation.engine_version,
        "outcome": simulation.outcome.value if simulation.outcome else None,
        "loss_reason": simulation.loss_reason.value if simulation.loss_reason else None,
        "point_of_no_return": point_to_data(simulation.point_of_no_return),
        "started_at": simulation.started_at,
        "ended_at": simulation.ended_at,
        "excluded_seconds": simulation.excluded_seconds,
        "coach_mode": simulation.coach_mode.value,
        "coach_pause_started_at": simulation.coach_pause_started_at,
        "coach_intervention_id": simulation.coach_intervention_id,
        "practice_seconds": simulation.practice_seconds,
        "rewind_count": simulation.rewind_count,
    }


def simulation_from_row(value: object) -> Simulation:
    row = cast(Mapping[str, object], value)
    return Simulation(
        id=cast(UUID, row["id"]),
        organization_id=cast(UUID, row["organization_id"]),
        scenario_version_id=cast(UUID, row["scenario_version_id"]),
        participant_membership_id=cast(UUID, row["participant_membership_id"]),
        active_branch_id=cast(UUID, row["active_branch_id"]),
        status=SimulationStatus(str(row["status"])),
        state=state_from_data(row["state"]),
        revision=int(cast(int, row["revision"])),
        turn_index=int(cast(int, row["turn_index"])),
        event_sequence=int(cast(int, row["event_sequence"])),
        seed=int(cast(int, row["seed"])),
        pain_hypothesis=str(row["pain_hypothesis"]),
        engine_version=int(cast(int, row["engine_version"])),
        outcome=Outcome(str(row["outcome"])) if row["outcome"] is not None else None,
        loss_reason=(
            LossReason(str(row["loss_reason"])) if row["loss_reason"] is not None else None
        ),
        point_of_no_return=point_from_data(row["point_of_no_return"]),
        started_at=cast(datetime, row["started_at"]),
        ended_at=cast(datetime | None, row["ended_at"]),
        excluded_seconds=float(cast(float, row.get("excluded_seconds", 0))),
        coach_mode=CoachMode(str(row.get("coach_mode", "OFF"))),
        coach_pause_started_at=cast(datetime | None, row.get("coach_pause_started_at")),
        coach_intervention_id=cast(UUID | None, row.get("coach_intervention_id")),
        practice_seconds=int(cast(int, row.get("practice_seconds", 0))),
        rewind_count=int(cast(int, row.get("rewind_count", 0))),
    )


def branch_from_row(value: object) -> SimulationBranch:
    row = cast(Mapping[str, object], value)
    return SimulationBranch(
        cast(UUID, row["id"]),
        cast(UUID, row["organization_id"]),
        cast(UUID, row["simulation_id"]),
        BranchStatus(str(row["status"])),
        cast(datetime, row["created_at"]),
        cast(UUID | None, row.get("parent_branch_id")),
        cast(UUID | None, row.get("fork_snapshot_id")),
        int(cast(int, row.get("inherited_turn_index", 0))),
        int(cast(int, row.get("inherited_event_sequence", 0))),
    )


def snapshot_values(snapshot: SimulationSnapshot) -> dict[str, object]:
    return {
        "id": snapshot.id,
        "organization_id": snapshot.organization_id,
        "simulation_id": snapshot.simulation_id,
        "branch_id": snapshot.branch_id,
        "command_id": snapshot.command_id,
        "revision": snapshot.revision,
        "turn_index": snapshot.turn_index,
        "event_sequence": snapshot.event_sequence,
        "status": snapshot.status.value,
        "state": state_to_data(snapshot.state),
        "outcome": snapshot.outcome.value if snapshot.outcome else None,
        "loss_reason": snapshot.loss_reason.value if snapshot.loss_reason else None,
        "point_of_no_return": point_to_data(snapshot.point_of_no_return),
        "schema_version": snapshot.schema_version,
        "state_hash": snapshot.state_hash,
        "created_at": snapshot.created_at,
    }


def snapshot_from_row(value: object) -> SimulationSnapshot:
    row = cast(Mapping[str, object], value)
    snapshot = SimulationSnapshot(
        id=cast(UUID, row["id"]),
        organization_id=cast(UUID, row["organization_id"]),
        simulation_id=cast(UUID, row["simulation_id"]),
        branch_id=cast(UUID, row["branch_id"]),
        command_id=cast(UUID | None, row["command_id"]),
        revision=int(cast(int, row["revision"])),
        turn_index=int(cast(int, row["turn_index"])),
        event_sequence=int(cast(int, row["event_sequence"])),
        status=SimulationStatus(str(row["status"])),
        state=state_from_data(row["state"]),
        outcome=Outcome(str(row["outcome"])) if row["outcome"] is not None else None,
        loss_reason=(
            LossReason(str(row["loss_reason"])) if row["loss_reason"] is not None else None
        ),
        point_of_no_return=point_from_data(row["point_of_no_return"]),
        created_at=cast(datetime, row["created_at"]),
        schema_version=int(cast(int, row["schema_version"])),
    )
    if snapshot.state_hash != row["state_hash"]:
        raise Conflict("La huella del snapshot persistido no coincide con su contenido.")
    return snapshot


def turn_values(turn: SimulationTurn) -> dict[str, object]:
    return {
        "id": turn.id,
        "organization_id": turn.organization_id,
        "simulation_id": turn.simulation_id,
        "branch_id": turn.branch_id,
        "command_id": turn.command_id,
        "turn_index": turn.turn_index,
        "speaker": turn.speaker.value,
        "text": turn.text,
        "active_seconds": turn.active_seconds,
        "created_at": turn.created_at,
    }


def turn_from_row(value: object) -> SimulationTurn:
    row = cast(Mapping[str, object], value)
    return SimulationTurn(
        cast(UUID, row["id"]),
        cast(UUID, row["organization_id"]),
        cast(UUID, row["simulation_id"]),
        cast(UUID, row["branch_id"]),
        cast(UUID | None, row["command_id"]),
        int(cast(int, row["turn_index"])),
        Speaker(str(row["speaker"])),
        str(row["text"]),
        int(cast(int, row["active_seconds"])),
        cast(datetime, row["created_at"]),
    )


def event_values(event: SimulationEvent) -> dict[str, object]:
    return {
        "id": event.id,
        "organization_id": event.organization_id,
        "simulation_id": event.simulation_id,
        "branch_id": event.branch_id,
        "sequence": event.sequence,
        "event_type": event.event_type.value,
        "schema_version": event.schema_version,
        "details": dict(event.details),
        "turn_id": event.turn_id,
        "active_seconds": event.active_seconds,
        "occurred_at": event.occurred_at,
    }


def event_from_row(value: object) -> SimulationEvent:
    row = cast(Mapping[str, object], value)
    raw_details = _object(row["details"], "detalles del evento")
    details: list[tuple[str, EventScalar]] = []
    for key, value in raw_details.items():
        if value is not None and not isinstance(value, (str, int, bool)):
            raise Conflict("Los detalles persistidos del evento no son válidos.")
        details.append((key, value))
    return SimulationEvent(
        cast(UUID, row["id"]),
        cast(UUID, row["organization_id"]),
        cast(UUID, row["simulation_id"]),
        cast(UUID, row["branch_id"]),
        int(cast(int, row["sequence"])),
        EventType(str(row["event_type"])),
        cast(datetime, row["occurred_at"]),
        int(cast(int, row["active_seconds"])),
        cast(UUID | None, row["turn_id"]),
        tuple(sorted(details)),
        int(cast(int, row["schema_version"])),
    )


def fact_values(fact: DiscoveredFact) -> dict[str, object]:
    return {
        "id": fact.id,
        "organization_id": fact.organization_id,
        "simulation_id": fact.simulation_id,
        "branch_id": fact.branch_id,
        "scenario_version_id": fact.scenario_version_id,
        "fact_id": fact.fact_id,
        "fact_key": fact.fact_key,
        "prospect_turn_id": fact.prospect_turn_id,
        "question_turn_id": fact.question_turn_id,
        "provenance": fact.provenance.value,
        "pain_speaker": fact.pain_speaker.value if fact.pain_speaker else None,
        "created_at": fact.created_at,
    }


def fact_from_row(value: object) -> DiscoveredFact:
    row = cast(Mapping[str, object], value)
    return DiscoveredFact(
        cast(UUID, row["id"]),
        cast(UUID, row["organization_id"]),
        cast(UUID, row["simulation_id"]),
        cast(UUID, row["branch_id"]),
        cast(UUID, row["scenario_version_id"]),
        cast(UUID, row["fact_id"]),
        str(row["fact_key"]),
        cast(UUID, row["prospect_turn_id"]),
        cast(UUID | None, row["question_turn_id"]),
        FactProvenance(str(row["provenance"])),
        PainSpeaker(str(row["pain_speaker"])) if row["pain_speaker"] is not None else None,
        cast(datetime, row["created_at"]),
    )


def receipt_to_data(receipt: TurnReceipt) -> dict[str, object]:
    return {
        "simulation_id": str(receipt.simulation_id),
        "command_id": str(receipt.command_id),
        "revision": receipt.revision,
        "status": receipt.status.value,
        "prospect_text": receipt.prospect_text,
        "prospect_act": receipt.prospect_act.value,
        "outcome": receipt.outcome.value if receipt.outcome else None,
        "loss_reason": receipt.loss_reason.value if receipt.loss_reason else None,
    }


def command_from_row(value: object) -> StoredCommand:
    row = cast(Mapping[str, object], value)
    data = _object(row["receipt"], "resultado del comando")
    try:
        outcome = data.get("outcome")
        loss = data.get("loss_reason")
        receipt = TurnReceipt(
            UUID(str(data["simulation_id"])),
            UUID(str(data["command_id"])),
            _integer(data["revision"]),
            SimulationStatus(str(data["status"])),
            str(data["prospect_text"]),
            ProspectAct(str(data["prospect_act"])),
            Outcome(str(outcome)) if outcome is not None else None,
            LossReason(str(loss)) if loss is not None else None,
        )
        return StoredCommand(
            cast(UUID, row["id"]),
            str(row["input_hash"]),
            CommandStatus(str(row["status"])),
            receipt,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise Conflict("El resultado persistido del comando no es válido.") from error


def _object(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise Conflict(f"El {label} persistido no es válido.")
    return cast(dict[str, object], value)


def _strings(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise TypeError
    return tuple(value)


def _integer(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError
    return value
