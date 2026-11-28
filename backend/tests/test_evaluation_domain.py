from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from app.evaluations.domain.models import Criterion, Grade, SemanticEvaluation
from app.evaluations.domain.scoring import evaluate, source_hash, with_semantic
from app.scenarios.domain.models import AllowedDisclosure, ScenarioVersion, SpinLayer
from app.shared.errors import Conflict
from app.simulations.domain.engine import SimulationEngine
from app.simulations.domain.models import (
    BranchStatus,
    DiscoveredFact,
    EventType,
    FactProvenance,
    KnownFact,
    LossReason,
    Outcome,
    PainSpeaker,
    PointOfNoReturn,
    SimulationBranch,
    SimulationEvent,
    SimulationReplay,
    SimulationStatus,
    SimulationTurn,
    Speaker,
)
from tests.test_scenario_domain import NOW, version


def completed_replay(
    provenance: FactProvenance | None = None,
) -> tuple[SimulationReplay, ScenarioVersion]:
    sealed = version()
    start = SimulationEngine().start(sealed, uuid4(), "Hipótesis", 42, NOW)
    simulation = start.simulation
    question = SimulationTurn(
        uuid4(),
        simulation.organization_id,
        simulation.id,
        simulation.active_branch_id,
        uuid4(),
        1,
        Speaker.SDR,
        "¿Cómo gestionáis la certificación?",
        10,
        NOW + timedelta(seconds=10),
    )
    answer = SimulationTurn(
        uuid4(),
        simulation.organization_id,
        simulation.id,
        simulation.active_branch_id,
        question.command_id,
        2,
        Speaker.PROSPECT,
        "La certificación caducó hace dos meses.",
        10,
        question.created_at,
    )
    fact = next(fact for fact in sealed.facts if fact.key == "expired_certification")
    discoveries = (
        (
            DiscoveredFact(
                uuid4(),
                simulation.organization_id,
                simulation.id,
                simulation.active_branch_id,
                sealed.id,
                fact.id,
                fact.key,
                answer.id,
                question.id if provenance is FactProvenance.DISCOVERED_BY_QUESTION else None,
                provenance,
                PainSpeaker.PROSPECT,
                answer.created_at,
            ),
        )
        if provenance
        else ()
    )
    simulation = replace(
        simulation,
        status=SimulationStatus.ENDED,
        ended_at=NOW + timedelta(seconds=30),
        outcome=Outcome.INCOMPLETE,
        revision=3,
        turn_index=2,
        event_sequence=3,
        practice_seconds=10,
        state=replace(
            simulation.state,
            active_seconds=10,
            pain_speaker=PainSpeaker.PROSPECT if provenance else None,
            known_facts=simulation.state.known_facts
            + ((KnownFact(fact.key, provenance, 2),) if provenance else ()),
        ),
    )
    event = SimulationEvent(
        uuid4(),
        simulation.organization_id,
        simulation.id,
        simulation.active_branch_id,
        3,
        EventType.USER_TURN_RECEIVED,
        question.created_at,
        10,
        question.id,
        (("question_kind", "OPEN"),),
    )
    return SimulationReplay(
        simulation,
        (question, answer),
        (*start.events, event),
        (start.snapshot,),
        discoveries,
        (replace(start.branch, status=BranchStatus.CLOSED),),
    ), sealed


@pytest.mark.parametrize(
    "provenance, expected",
    [
        (None, 0),
        (FactProvenance.DISCOVERED_BY_QUESTION, 100),
        (FactProvenance.VOLUNTEERED_BY_PROSPECT, 25),
    ],
)
def test_weighted_spin_and_provenance(provenance: FactProvenance | None, expected: int) -> None:
    replay, sealed = completed_replay(provenance)
    result = evaluate(replay, sealed)
    problem = next(item for item in result.spin if item.layer is SpinLayer.PROBLEM)
    assert problem.score == expected and problem.possible_weight == 8
    assert result.spin[0].score is None and result.spin[0].possible_weight == 0
    assert result.dimensions[0].score == expected * 8 / 20
    assert set(result.excluded_fact_keys) == {"public_certification", "office_move"}
    assert result.metrics.open_questions == 1
    assert result.metrics.active_seconds == 30 and result.metrics.confirmed_turn_seconds == 10
    assert result.metrics.sdr_words == 4 and result.metrics.prospect_words == 6
    assert result.metrics.sdr_talk_percent == 40
    assert result.source_hash == source_hash(replay, sealed)
    assert evaluate(replay, sealed) == result


@pytest.mark.parametrize(
    "outcome, expected",
    [
        (Outcome.QUALIFIED_MEETING_BOOKED, 100),
        (Outcome.MEETING_BOOKED, 40),
        (Outcome.INCOMPLETE, 0),
        (Outcome.LOST, 0),
    ],
)
def test_meeting_quality_is_confirmed_outcome(outcome: Outcome, expected: int) -> None:
    replay, sealed = completed_replay()
    replay = replace(
        replay,
        simulation=replace(
            replay.simulation,
            outcome=outcome,
            loss_reason=LossReason.HANG_UP if outcome is Outcome.LOST else None,
        ),
    )
    result = evaluate(replay, sealed)
    assert result.dimensions[1].score == expected
    assert result.overall == expected * 0.25


@pytest.mark.parametrize(
    "speaker, overall",
    [
        (None, 0),
        (PainSpeaker.SDR, 0),
        (PainSpeaker.SHARED_AMBIGUOUS, 3.75),
        (PainSpeaker.PROSPECT, 15),
    ],
)
def test_pain_credit_preserves_speaker(speaker: PainSpeaker | None, overall: float) -> None:
    replay, sealed = completed_replay()
    replay = replace(
        replay,
        simulation=replace(
            replay.simulation, state=replace(replay.simulation.state, pain_speaker=speaker)
        ),
    )
    assert evaluate(replay, sealed).overall == overall


def test_missed_available_vs_blocked_and_never_denominator() -> None:
    replay, sealed = completed_replay()
    result = evaluate(replay, sealed)
    implication = next(item for item in result.missed_opportunities if item.key == "lost_contract")
    assert not implication.available_during_call
    assert any("expired_certification" in reason for reason in implication.missing_at_close)
    assert implication.weight == 12 and "consecuencias" in implication.suggested_approach
    facts = tuple(
        replace(fact, allowed_disclosure=AllowedDisclosure.NEVER_DURING_CALL)
        if fact.key == "lost_contract"
        else fact
        for fact in sealed.facts
    )
    sealed = replace(sealed, facts=facts)
    result = evaluate(replay, sealed)
    assert "lost_contract" in result.excluded_fact_keys
    assert len(result.missed_opportunities) == 1


def test_loss_point_references_exact_turn_and_hash_changes() -> None:
    replay, sealed = completed_replay()
    point = PointOfNoReturn(1, 3, replay.turns[0].created_at, "Confianza perdida", "trust_floor")
    replay = replace(
        replay,
        simulation=replace(
            replay.simulation,
            point_of_no_return=point,
            outcome=Outcome.LOST,
            loss_reason=LossReason.TRUST_LOST,
        ),
    )
    result = evaluate(replay, sealed)
    assert result.metrics.point_of_no_return is not None
    assert result.metrics.point_of_no_return.turn_id == replay.turns[0].id
    assert result.metrics.loss_reason is LossReason.TRUST_LOST
    assert source_hash(replay, sealed) != source_hash(replace(replay, turns=()), sealed)


def test_multiple_evidence_keeps_best_credit_without_counting_twice() -> None:
    replay, sealed = completed_replay(FactProvenance.DISCOVERED_BY_QUESTION)
    weaker = replace(
        replay.discovered_facts[0],
        id=uuid4(),
        provenance=FactProvenance.VOLUNTEERED_BY_PROSPECT,
        question_turn_id=None,
    )
    replay = replace(replay, discovered_facts=(*replay.discovered_facts, weaker))
    result = evaluate(replay, sealed)
    assert result.dimensions[0].score == 40 and len(result.facts) == 1
    assert result.facts[0].provenance is FactProvenance.DISCOVERED_BY_QUESTION


def test_nested_lineage_excludes_discarded_facts_and_words() -> None:
    replay, sealed = completed_replay(FactProvenance.DISCOVERED_BY_QUESTION)
    parent = replace(replay.branches[0], status=BranchStatus.DISCARDED)
    child = SimulationBranch(
        uuid4(),
        parent.organization_id,
        parent.simulation_id,
        BranchStatus.CLOSED,
        NOW,
        parent.id,
        uuid4(),
        0,
        1,
    )
    replay = replace(
        replay,
        simulation=replace(
            replay.simulation,
            active_branch_id=child.id,
            turn_index=0,
            rewind_count=1,
            state=replace(replay.simulation.state, known_facts=(), pain_speaker=None),
        ),
        branches=(parent, child),
    )
    result = evaluate(replay, sealed)
    assert result.facts == () and result.overall == 0
    assert result.metrics.sdr_words == 0 and result.metrics.sdr_talk_percent is None
    assert result.metrics.assisted and result.metrics.practice_seconds == 10


def test_empty_call_and_missing_semantic_are_not_fabricated() -> None:
    replay, sealed = completed_replay()
    result = with_semantic(evaluate(replay, sealed), SemanticEvaluation("NO_EVIDENCE"))
    assert all(item.score is None for item in result.dimensions[2:])
    assert {item.name for item in result.dimensions[2:]} == {item.value for item in Criterion}
    assert Grade.STRONG.value == "STRONG"


def test_historical_availability_and_noise_are_measured_from_effective_evidence() -> None:
    replay, sealed = completed_replay()
    simulation = replay.simulation
    unlocked = SimulationEvent(
        uuid4(),
        simulation.organization_id,
        simulation.id,
        simulation.active_branch_id,
        4,
        EventType.FACT_UNLOCKED,
        NOW,
        0,
        details=(("fact_key", "expired_certification"),),
    )
    noise = SimulationEvent(
        uuid4(),
        simulation.organization_id,
        simulation.id,
        simulation.active_branch_id,
        5,
        EventType.ANALYSIS_EVIDENCE,
        NOW,
        10,
        replay.turns[0].id,
        (("kind", "FACT_CANDIDATE"), ("value", "office_move"), ("accepted", True)),
    )
    replay = replace(
        replay,
        simulation=replace(simulation, event_sequence=5),
        events=(*replay.events, unlocked, noise),
    )
    result = evaluate(replay, sealed)
    assert result.metrics.noise_question_turns == 1 and result.metrics.noise_active_seconds == 10
    missed = next(
        item for item in result.missed_opportunities if item.key == "expired_certification"
    )
    assert missed.available_during_call
    assert missed.missing_at_close == ("No hubo una respuesta confirmada que revelara este hecho.",)


@pytest.mark.parametrize("status", [SimulationStatus.RUNNING, SimulationStatus.PAUSED_ERROR])
def test_no_evaluation_during_call(status: SimulationStatus) -> None:
    replay, sealed = completed_replay()
    replay = replace(
        replay, simulation=replace(replay.simulation, status=status, ended_at=None, outcome=None)
    )
    with pytest.raises(Conflict):
        evaluate(replay, sealed)
