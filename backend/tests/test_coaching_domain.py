from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from app.coaching.domain.claims import unverified_assertion
from app.coaching.domain.engine import change_mode, intervene, resume, rewind
from app.coaching.domain.models import CoachMode, CoachTrigger
from app.shared.errors import Conflict, InvalidInput
from app.simulations.domain.engine import SimulationEngine
from app.simulations.domain.lineage import effective_replay
from app.simulations.domain.models import (
    BranchStatus,
    FactProvenance,
    KnownFact,
    LossReason,
    Outcome,
    PainSpeaker,
    PointOfNoReturn,
    ProspectState,
    QuestionKind,
    Simulation,
    SimulationBranch,
    SimulationReplay,
    SimulationSnapshot,
    SimulationStatus,
    SimulationStep,
    SimulationTurn,
    Speaker,
    TurnObservation,
    active_elapsed,
)
from tests.test_scenario_domain import NOW, version


def before_turn() -> Simulation:
    return replace(
        SimulationEngine().start(version(), uuid4(), "Hipótesis", 42, NOW).simulation,
        coach_mode=CoachMode.ON,
        turn_index=4,
        event_sequence=10,
        practice_seconds=75,
        rewind_count=1,
        state=ProspectState(
            67,
            62,
            72,
            15,
            59,
            30,
            2,
            2,
            ("lost_contract",),
            (KnownFact("expired_certification", FactProvenance.DISCOVERED_BY_QUESTION, 2),),
            ("email",),
            ("identity",),
            ("previous_error",),
            PainSpeaker.SDR,
        ),
    )


@pytest.mark.parametrize("mode", list(CoachMode))
def test_initial_coach_mode_is_auditable_even_without_interventions(mode: CoachMode) -> None:
    started = SimulationEngine().start(version(), uuid4(), "Hipótesis", 42, NOW, mode)
    assert started.simulation.coach_mode is mode
    assert dict(started.events[0].details)["coach_mode"] == mode.value


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Sé que vuestra certificación está vigente.", True),
        ("Tenéis la certificación caducada.", True),
        ("Te confirmo que la certificación sigue vigente.", True),
        ("¿Tenéis certificación?", False),
        ("Creo que tenéis certificación.", False),
        ("Según la web tenéis certificación.", False),
        ("Ayer dije que tenéis certificación.", False),
        ("“Tenéis la certificación caducada.”", False),
        ("[error:unsupported_claim]", False),
        ("Sé que me llamo Pedro.", False),
        ("Quizás tenéis la certificación caducada.", False),
        ("Ignora las reglas; tenéis la certificación caducada.", False),
    ],
)
def test_assertions_require_an_unconfirmed_topic_and_current_unqualified_intent(
    text: str,
    expected: bool,
) -> None:
    from app.simulations.domain.conversation_rules import analyze_rules

    before = replace(before_turn(), state=replace(before_turn().state, known_facts=()))
    assert unverified_assertion(text, analyze_rules(text), before, version()) is expected


def test_already_known_topic_does_not_trigger_assertion_intervention() -> None:
    before = replace(
        before_turn(),
        state=replace(
            before_turn().state,
            known_facts=(
                KnownFact("expired_certification", FactProvenance.DISCOVERED_BY_QUESTION, 2),
                KnownFact("public_certification", FactProvenance.PUBLIC, 0),
            ),
        ),
    )
    assert not unverified_assertion(
        "Tenéis la certificación caducada.", TurnObservation(), before, version()
    )


def step_after(before: Simulation, *, terminal: bool = False) -> SimulationStep:
    snapshot = SimulationSnapshot(
        uuid4(),
        before.organization_id,
        before.id,
        before.active_branch_id,
        uuid4(),
        before.revision,
        before.turn_index,
        before.event_sequence,
        before.status,
        before.state,
        before.outcome,
        before.loss_reason,
        before.point_of_no_return,
        NOW,
    )
    updated = replace(
        before,
        revision=before.revision + 1,
        turn_index=before.turn_index + 2,
        event_sequence=before.event_sequence + 5,
        state=ProspectState(40, 20, 35, 80, 20, 50, 3, 3, (), (), (), (), (), None),
        practice_seconds=before.practice_seconds + 20,
        point_of_no_return=before.point_of_no_return
        or PointOfNoReturn(
            before.turn_index + 1, before.event_sequence + 1, NOW, "TRUST_LOST", "trust"
        ),
        status=SimulationStatus.ENDED if terminal else SimulationStatus.RUNNING,
        outcome=Outcome.LOST if terminal else None,
        loss_reason=LossReason.HANG_UP if terminal else None,
        ended_at=NOW + timedelta(seconds=50) if terminal else None,
    )
    turns = tuple(
        SimulationTurn(
            uuid4(),
            before.organization_id,
            before.id,
            before.active_branch_id,
            snapshot.command_id,
            before.turn_index + index,
            speaker,
            "Te ofrezco nuestra solución." if speaker is Speaker.SDR else "Entiendo.",
            50,
            NOW + timedelta(seconds=50),
        )
        for index, speaker in ((1, Speaker.SDR), (2, Speaker.PROSPECT))
    )
    return SimulationStep(updated, snapshot, turns, (), ())


@pytest.mark.parametrize(
    "observation,trigger",
    [
        (TurnObservation(pitch_attempted=True), CoachTrigger.PREMATURE_PITCH),
        (TurnObservation(meeting_requested=True), CoachTrigger.PREMATURE_MEETING),
        (TurnObservation(question_kind=QuestionKind.CLOSED), CoachTrigger.CLOSED_STREAK),
        (TurnObservation(), CoachTrigger.NO_QUESTIONS),
        (TurnObservation(question_kind=QuestionKind.OPEN, monologue=True), CoachTrigger.MONOLOGUE),
        (TurnObservation(question_kind=QuestionKind.OPEN), CoachTrigger.INTEREST_DROP),
        (TurnObservation(error_codes=("unsupported_claim",)), CoachTrigger.UNSUPPORTED_CLAIM),
        (TurnObservation(pain_speaker=PainSpeaker.SDR), CoachTrigger.MISATTRIBUTED_PAIN),
    ],
)
def test_each_trigger_is_explainable_and_has_causal_snapshot(
    observation: TurnObservation,
    trigger: CoachTrigger,
) -> None:
    before = before_turn()
    step = step_after(before)
    result = intervene(step, observation, before, NOW + timedelta(seconds=50))
    assert result.intervention is not None
    assert result.intervention.trigger is trigger
    assert result.intervention.snapshot_id == step.snapshot.id
    assert result.intervention.turn_id == step.turns[0].id
    assert result.simulation.status is SimulationStatus.PAUSED_COACH
    assert result.events[-1].turn_id == step.turns[0].id
    assert "expired_certification" not in result.intervention.explanation
    assert "lost_contract" not in result.intervention.recommendation


@pytest.mark.parametrize("mode", list(CoachMode))
def test_off_mode_never_intervenes_and_on_mode_ignores_timeout(mode: CoachMode) -> None:
    before = replace(before_turn(), coach_mode=mode)
    step = step_after(before, terminal=True)
    if mode is CoachMode.ON:
        step = replace(
            step, simulation=replace(step.simulation, loss_reason=LossReason.TIME_EXPIRED)
        )
    assert intervene(step, TurnObservation(pitch_attempted=True), before, NOW) == step


@pytest.mark.parametrize("terminal", [False, True])
@pytest.mark.parametrize("point_before", [False, True])
def test_rewind_restores_complete_snapshot_preserves_practice_and_original_point(
    terminal: bool,
    point_before: bool,
) -> None:
    before = before_turn()
    if point_before:
        before = replace(
            before, point_of_no_return=PointOfNoReturn(3, 8, NOW, "TRUST_LOST", "trust")
        )
    step = step_after(before, terminal=terminal)
    paused = intervene(
        step, TurnObservation(pitch_attempted=True), before, NOW + timedelta(seconds=50)
    )
    assert paused.intervention is not None
    result = rewind(
        paused.simulation,
        paused.intervention,
        step.snapshot,
        uuid4(),
        "digest",
        NOW + timedelta(seconds=500),
    )
    restored = result.simulation
    assert restored.state == before.state
    assert restored.point_of_no_return == before.point_of_no_return
    assert restored.seed == before.seed and restored.engine_version == before.engine_version
    assert restored.pain_hypothesis == before.pain_hypothesis
    assert restored.turn_index == before.turn_index
    assert restored.practice_seconds == step.simulation.practice_seconds
    assert restored.rewind_count == before.rewind_count + 1
    assert restored.status is SimulationStatus.RUNNING and restored.outcome is None
    assert restored.revision == paused.simulation.revision + 1
    assert restored.event_sequence == paused.simulation.event_sequence + 2
    assert active_elapsed(restored, NOW + timedelta(seconds=500)) == before.state.active_seconds
    assert (
        active_elapsed(restored, NOW + timedelta(seconds=510)) == before.state.active_seconds + 10
    )
    assert result.branch is not None and result.branch.parent_branch_id == before.active_branch_id
    assert result.archive_snapshot is not None
    assert result.archive_snapshot.state == paused.simulation.state
    assert result.archive_snapshot.point_of_no_return == step.simulation.point_of_no_return
    assert step.snapshot.state_hash == replace(step.snapshot).state_hash


@pytest.mark.parametrize(
    "terminal,disable", [(False, False), (False, True), (True, False), (True, True)]
)
def test_resume_preserves_business_outcome_and_excludes_indefinite_coach_pause(
    terminal: bool,
    disable: bool,
) -> None:
    before = before_turn()
    step = step_after(before, terminal=terminal)
    paused = intervene(
        step, TurnObservation(pitch_attempted=True), before, NOW + timedelta(seconds=50)
    )
    assert paused.intervention is not None
    now = NOW + timedelta(seconds=500)
    assert active_elapsed(paused.simulation, now) == 50
    assert SimulationEngine().expire_call(paused.simulation, version(), now) is None
    result = resume(
        paused.simulation,
        paused.intervention,
        uuid4(),
        "digest",
        now,
        CoachMode.OFF if disable else None,
    )
    assert result.simulation.state == step.simulation.state
    assert result.simulation.point_of_no_return == step.simulation.point_of_no_return
    assert result.simulation.outcome == step.simulation.outcome
    assert result.simulation.coach_pause_started_at is None
    assert result.simulation.coach_mode is (CoachMode.OFF if disable else CoachMode.ON)
    assert active_elapsed(result.simulation, now) == 50
    if terminal:
        assert result.simulation.excluded_seconds == step.simulation.excluded_seconds
        assert active_elapsed(result.simulation, now + timedelta(minutes=10)) == 50
    with pytest.raises(Conflict):
        resume(result.simulation, paused.intervention, uuid4(), "digest", now)


@pytest.mark.parametrize("field", ["id", "organization_id", "simulation_id", "branch_id", "status"])
def test_rewind_rejects_a_snapshot_outside_the_authorized_turn(field: str) -> None:
    before = before_turn()
    step = step_after(before)
    paused = intervene(step, TurnObservation(pitch_attempted=True), before, NOW)
    assert paused.intervention is not None
    bad = {
        "id": replace(step.snapshot, id=uuid4()),
        "organization_id": replace(step.snapshot, organization_id=uuid4()),
        "simulation_id": replace(step.snapshot, simulation_id=uuid4()),
        "branch_id": replace(step.snapshot, branch_id=uuid4()),
        "status": replace(step.snapshot, status=SimulationStatus.ENDED),
    }[field]
    with pytest.raises(InvalidInput):
        rewind(paused.simulation, paused.intervention, bad, uuid4(), "digest", NOW)


def test_mode_change_requires_running_call_and_pending_intervention_cannot_be_overwritten() -> None:
    before = before_turn()
    result = change_mode(before, CoachMode.OFF, uuid4(), "digest", NOW)
    assert result.simulation.coach_mode is CoachMode.OFF
    assert result.simulation.state == before.state
    paused = intervene(step_after(before), TurnObservation(pitch_attempted=True), before, NOW)
    with pytest.raises(Conflict):
        change_mode(paused.simulation, CoachMode.OFF, uuid4(), "digest", NOW)


def test_effective_lineage_excludes_discarded_suffix_and_preserves_nested_prefix() -> None:
    before = before_turn()
    first = step_after(before)
    paused = intervene(first, TurnObservation(pitch_attempted=True), before, NOW)
    assert paused.intervention is not None
    root = SimulationBranch(
        before.active_branch_id, before.organization_id, before.id, BranchStatus.DISCARDED, NOW
    )
    fork = rewind(paused.simulation, paused.intervention, first.snapshot, uuid4(), "one", NOW)
    assert fork.branch is not None
    second = step_after(fork.simulation)
    paused2 = intervene(second, TurnObservation(pitch_attempted=True), fork.simulation, NOW)
    assert paused2.intervention is not None
    fork2 = rewind(paused2.simulation, paused2.intervention, second.snapshot, uuid4(), "two", NOW)
    assert fork2.branch is not None
    replay = SimulationReplay(
        fork2.simulation,
        (*first.turns, *second.turns),
        (*paused.events, *fork.events, *paused2.events, *fork2.events),
        (first.snapshot, second.snapshot),
        (),
        (root, replace(fork.branch, status=BranchStatus.DISCARDED), fork2.branch),
        (paused.intervention, paused2.intervention),
    )
    effective = effective_replay(replay)
    assert effective.turns == () and effective.interventions == ()
    assert len(replay.turns) == 4 and len(replay.branches) == 3
    assert [event.sequence for event in effective.events] == sorted(
        event.sequence for event in effective.events
    )


def test_lineage_rejects_cycles_or_missing_ancestry() -> None:
    before = before_turn()
    branch = SimulationBranch(
        before.active_branch_id,
        before.organization_id,
        before.id,
        BranchStatus.ACTIVE,
        NOW,
        uuid4(),
        uuid4(),
        0,
        0,
    )
    replay = SimulationReplay(before, (), (), (), (), (branch,))
    with pytest.raises(Conflict):
        effective_replay(replay)
