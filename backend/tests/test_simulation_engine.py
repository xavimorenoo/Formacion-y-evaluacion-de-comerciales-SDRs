from dataclasses import replace
from uuid import uuid4

import pytest

from app.scenarios.domain.models import DifficultyPreset, DifficultySettings, ScenarioVersion
from app.shared.errors import Conflict, InvalidInput
from app.simulations.domain.engine import SimulationEngine, condition_matches
from app.simulations.domain.models import (
    EventType,
    FactProvenance,
    LossReason,
    Outcome,
    PainSpeaker,
    ProspectAct,
    ProspectPlan,
    QuestionKind,
    Simulation,
    SimulationStatus,
    SimulationStep,
    TurnObservation,
)
from tests.test_scenario_domain import NOW, persona, version


def test_locked_fact_is_neither_sent_to_prospect_nor_revealed() -> None:
    engine = SimulationEngine()
    sealed = version()
    started = engine.start(sealed, uuid4(), "La certificación puede ser un problema.", 7, NOW)
    pending = engine.prepare_turn(
        started.simulation,
        sealed,
        uuid4(),
        1,
        "¿Qué impacto económico ha tenido?",
        TurnObservation(QuestionKind.OPEN, ("lost_contract",), elapsed_seconds=10),
        NOW,
    )
    assert "lost_contract" not in {item.key for item in pending.prospect_context.available_facts}
    with pytest.raises(InvalidInput, match="fact no autorizado"):
        engine.complete_turn(
            pending,
            sealed,
            ProspectPlan("Perdimos un contrato.", reveal_fact_keys=("lost_contract",)),
            NOW,
        )


def test_discovered_prerequisite_unlocks_dependent_fact_on_a_later_turn() -> None:
    engine = SimulationEngine()
    sealed = version(persona=replace(persona(), skepticism=0))
    started = engine.start(sealed, uuid4(), "La certificación está caducada.", 11, NOW)
    first = _step(
        engine,
        sealed,
        started.simulation,
        TurnObservation(QuestionKind.OPEN, ("expired_certification",), elapsed_seconds=12),
        ProspectPlan(
            "La certificación caducó hace dos meses.",
            reveal_fact_keys=("expired_certification",),
        ),
    )
    assert first.discovered_facts[0].provenance is FactProvenance.DISCOVERED_BY_QUESTION
    second_pending = engine.prepare_turn(
        first.simulation,
        sealed,
        uuid4(),
        first.simulation.revision,
        "¿Qué consecuencias económicas produjo?",
        TurnObservation(QuestionKind.OPEN, ("lost_contract",), elapsed_seconds=14),
        NOW,
    )
    assert "lost_contract" in {item.key for item in second_pending.prospect_context.available_facts}
    second = engine.complete_turn(
        second_pending,
        sealed,
        ProspectPlan(
            "Perdimos una oportunidad de 180.000 euros.",
            reveal_fact_keys=("lost_contract",),
        ),
        NOW,
    )
    assert {item.fact_key for item in second.discovered_facts} == {"lost_contract"}
    assert EventType.FACT_UNLOCKED in {item.event_type for item in second.events}


def test_volunteered_fact_has_distinct_provenance_without_question_credit() -> None:
    engine = SimulationEngine()
    sealed = version(
        difficulty=replace(
            DifficultySettings.from_preset(DifficultyPreset.MEDIUM),
            unlock_threshold=0,
        )
    )
    simulation = engine.start(sealed, uuid4(), "", 3, NOW).simulation
    step = _step(
        engine,
        sealed,
        simulation,
        TurnObservation(elapsed_seconds=4),
        ProspectPlan(
            "Por cierto, acabamos de cambiar de oficina.",
            reveal_fact_keys=("office_move",),
        ),
    )
    evidence = step.discovered_facts[0]
    assert evidence.provenance is FactProvenance.VOLUNTEERED_BY_PROSPECT
    assert evidence.question_turn_id is None


def test_point_of_no_return_is_irreversible_and_blocks_late_meeting() -> None:
    engine = SimulationEngine()
    sealed = version(
        difficulty=replace(
            DifficultySettings.from_preset(DifficultyPreset.MEDIUM),
            unlock_threshold=0,
        )
    )
    simulation = engine.start(sealed, uuid4(), "", 9, NOW).simulation
    for _ in range(2):
        step = _step(
            engine,
            sealed,
            simulation,
            TurnObservation(pitch_attempted=True, elapsed_seconds=5),
            ProspectPlan("No veo que esto tenga relación conmigo."),
        )
        simulation = step.simulation
    point = simulation.point_of_no_return
    assert point is not None
    recovered = _step(
        engine,
        sealed,
        simulation,
        TurnObservation(QuestionKind.OPEN, ("expired_certification",), elapsed_seconds=5),
        ProspectPlan(
            "Sí, la certificación está caducada.",
            reveal_fact_keys=("expired_certification",),
        ),
    )
    assert recovered.simulation.point_of_no_return == point
    lost = _step(
        engine,
        sealed,
        recovered.simulation,
        TurnObservation(meeting_requested=True, elapsed_seconds=5),
        ProspectPlan("De acuerdo.", ProspectAct.ACCEPT_MEETING),
    )
    assert lost.simulation.status is SimulationStatus.ENDED
    assert lost.simulation.outcome is Outcome.LOST
    assert lost.simulation.loss_reason is LossReason.TRUST_LOST


def test_problem_implication_and_prospect_pain_qualify_an_accepted_meeting() -> None:
    engine = SimulationEngine()
    sealed = version(persona=replace(persona(), skepticism=0))
    simulation = engine.start(sealed, uuid4(), "Hay impacto comercial.", 4, NOW).simulation
    problem = _step(
        engine,
        sealed,
        simulation,
        TurnObservation(
            QuestionKind.OPEN,
            ("expired_certification",),
            pain_speaker=PainSpeaker.PROSPECT,
            elapsed_seconds=10,
        ),
        ProspectPlan(
            "Nos preocupa tener la certificación caducada.",
            reveal_fact_keys=("expired_certification",),
        ),
    )
    implication = _step(
        engine,
        sealed,
        problem.simulation,
        TurnObservation(QuestionKind.OPEN, ("lost_contract",), elapsed_seconds=10),
        ProspectPlan("Ya hemos perdido un contrato.", reveal_fact_keys=("lost_contract",)),
    )
    meeting = _step(
        engine,
        sealed,
        implication.simulation,
        TurnObservation(meeting_requested=True, elapsed_seconds=5),
        ProspectPlan("Agendemos la reunión.", ProspectAct.ACCEPT_MEETING),
    )
    assert meeting.simulation.outcome is Outcome.QUALIFIED_MEETING_BOOKED
    assert meeting.simulation.loss_reason is None


def test_sdr_pain_does_not_qualify_the_same_meeting() -> None:
    engine = SimulationEngine()
    sealed = version(persona=replace(persona(), skepticism=0))
    simulation = engine.start(sealed, uuid4(), "", 4, NOW).simulation
    problem = _step(
        engine,
        sealed,
        simulation,
        TurnObservation(
            QuestionKind.OPEN,
            ("expired_certification",),
            pain_speaker=PainSpeaker.SDR,
        ),
        ProspectPlan("Sí.", reveal_fact_keys=("expired_certification",)),
    )
    implication = _step(
        engine,
        sealed,
        problem.simulation,
        TurnObservation(QuestionKind.OPEN, ("lost_contract",)),
        ProspectPlan("Perdimos un contrato.", reveal_fact_keys=("lost_contract",)),
    )
    meeting = _step(
        engine,
        sealed,
        implication.simulation,
        TurnObservation(meeting_requested=True),
        ProspectPlan("De acuerdo.", ProspectAct.ACCEPT_MEETING),
    )
    assert meeting.simulation.outcome is Outcome.MEETING_BOOKED


def test_time_limit_has_priority_over_the_prospect_plan() -> None:
    engine = SimulationEngine()
    sealed = version(
        difficulty=replace(
            DifficultySettings.from_preset(DifficultyPreset.MEDIUM),
            time_limit_seconds=180,
        )
    )
    simulation = engine.start(sealed, uuid4(), "", 1, NOW).simulation
    result = _step(
        engine,
        sealed,
        simulation,
        TurnObservation(elapsed_seconds=180),
        ProspectPlan("Continúa."),
    )
    assert result.simulation.outcome is Outcome.LOST
    assert result.simulation.loss_reason is LossReason.TIME_EXPIRED


def test_objection_is_triggered_and_resolved_by_its_sealed_conditions() -> None:
    engine = SimulationEngine()
    sealed = version(
        persona=replace(persona(), skepticism=0),
        difficulty=replace(
            DifficultySettings.from_preset(DifficultyPreset.MEDIUM),
            unlock_threshold=0,
        ),
    )
    simulation = engine.start(sealed, uuid4(), "", 5, NOW).simulation
    triggered = _step(
        engine,
        sealed,
        simulation,
        TurnObservation(error_codes=("bad_opener",)),
        ProspectPlan("Envíame la información por correo.", ProspectAct.REQUEST_EMAIL),
    )
    assert triggered.simulation.state.active_objections == ("send_email",)
    assert EventType.OBJECTION_TRIGGERED in {item.event_type for item in triggered.events}

    resolved = _step(
        engine,
        sealed,
        triggered.simulation,
        TurnObservation(
            QuestionKind.OPEN,
            ("expired_certification",),
            addressed_objection="send_email",
        ),
        ProspectPlan("La certificación caducó.", reveal_fact_keys=("expired_certification",)),
    )
    assert resolved.simulation.state.active_objections == ()
    assert resolved.simulation.state.resolved_objections == ("send_email",)
    assert EventType.OBJECTION_RESOLVED in {item.event_type for item in resolved.events}


def test_hang_up_ends_the_call_and_rejects_any_later_turn() -> None:
    engine = SimulationEngine()
    sealed = version()
    simulation = engine.start(sealed, uuid4(), "", 6, NOW).simulation
    ended = _step(
        engine,
        sealed,
        simulation,
        TurnObservation(),
        ProspectPlan("No me interesa. Adiós.", ProspectAct.HANG_UP),
    )
    assert ended.simulation.status is SimulationStatus.ENDED
    assert ended.simulation.outcome is Outcome.LOST
    assert ended.simulation.loss_reason is LossReason.HANG_UP
    with pytest.raises(Conflict, match="ya no acepta turnos"):
        engine.prepare_turn(
            ended.simulation,
            sealed,
            uuid4(),
            ended.simulation.revision,
            "Un momento",
            TurnObservation(),
            NOW,
        )


def test_participant_can_end_a_running_call_as_incomplete() -> None:
    engine = SimulationEngine()
    started = engine.start(version(), uuid4(), "Hipótesis", 8, NOW)
    ending = engine.end_call(started.simulation, NOW)
    assert ending.simulation.status is SimulationStatus.ENDED
    assert ending.simulation.outcome is Outcome.INCOMPLETE
    assert ending.simulation.loss_reason is None
    assert ending.simulation.revision == 2
    assert ending.snapshot.status is SimulationStatus.ENDED
    assert ending.events[0].event_type is EventType.SIMULATION_ENDED
    with pytest.raises(Conflict, match="ya ha finalizado"):
        engine.end_call(ending.simulation, NOW)


def test_effective_resistance_and_unlock_threshold_change_the_call() -> None:
    engine = SimulationEngine()
    medium = DifficultySettings.from_preset(DifficultyPreset.MEDIUM)
    low_resistance = version(difficulty=replace(medium, resistance=25))
    high_resistance = version(difficulty=replace(medium, resistance=80))
    low_start = engine.start(low_resistance, uuid4(), "", 7, NOW)
    high_start = engine.start(high_resistance, uuid4(), "", 7, NOW)
    assert low_start.simulation.state.interest > high_start.simulation.state.interest

    gated = version(
        persona=replace(persona(), skepticism=0),
        difficulty=replace(
            medium,
            unlock_threshold=100,
        ),
    )
    pending = engine.prepare_turn(
        engine.start(gated, uuid4(), "", 7, NOW).simulation,
        gated,
        uuid4(),
        1,
        "¿Qué ocurrió con la certificación?",
        TurnObservation(QuestionKind.OPEN, ("expired_certification",)),
        NOW,
    )
    assert "expired_certification" not in {
        fact.key for fact in pending.prospect_context.available_facts
    }


def test_condition_evaluator_uses_current_observation_and_known_provenance() -> None:
    engine = SimulationEngine()
    sealed = version(persona=replace(persona(), skepticism=0))
    simulation = engine.start(sealed, uuid4(), "", 2, NOW).simulation
    problem = _step(
        engine,
        sealed,
        simulation,
        TurnObservation(QuestionKind.OPEN, ("expired_certification",)),
        ProspectPlan("Caducó.", reveal_fact_keys=("expired_certification",)),
    )
    implication = next(item for item in sealed.facts if item.key == "lost_contract")
    assert condition_matches(
        implication.unlock_condition,
        problem.simulation.state,
        TurnObservation(QuestionKind.OPEN, ("lost_contract",)),
    )


def test_snapshot_hash_covers_the_full_restorable_frame() -> None:
    started = SimulationEngine().start(version(), uuid4(), "Hipótesis", 14, NOW)
    assert len(started.snapshot.state_hash) == 64
    changed = replace(started.snapshot, turn_index=1)
    assert changed.state_hash != started.snapshot.state_hash


def _step(
    engine: SimulationEngine,
    sealed: ScenarioVersion,
    simulation: Simulation,
    observation: TurnObservation,
    plan: ProspectPlan,
) -> SimulationStep:
    pending = engine.prepare_turn(
        simulation,
        sealed,
        uuid4(),
        simulation.revision,
        "Turno de prueba",
        observation,
        NOW,
    )
    return engine.complete_turn(pending, sealed, plan, NOW)
