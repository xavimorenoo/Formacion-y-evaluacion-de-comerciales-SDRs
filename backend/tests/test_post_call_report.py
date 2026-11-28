from dataclasses import replace
from uuid import uuid4

import pytest

from app.evaluations.domain.report import state_points
from app.evaluations.domain.report_events import report_timeline, report_turns
from app.simulations.domain.lineage import effective_replay
from app.simulations.domain.models import (
    BranchStatus,
    EventType,
    SimulationBranch,
    SimulationEvent,
    SimulationReplay,
)
from tests.test_evaluation_domain import completed_replay
from tests.test_scenario_domain import NOW


def test_projection_keeps_exact_unicode_evidence_without_analysis_metadata() -> None:
    replay, sealed = completed_replay()
    turn = replace(replay.turns[0], text="😀 ¿Cómo gestionáis esto?")
    text = turn.text
    analysis = SimulationEvent(
        uuid4(),
        turn.organization_id,
        turn.simulation_id,
        turn.branch_id,
        4,
        EventType.TURN_ANALYZED,
        NOW,
        10,
        turn.id,
        (
            ("question_kind", "OPEN"),
            ("question_quality", "FOCUSED"),
            ("provider_prompt", "private prompt"),
        ),
    )
    evidence = replace(
        analysis,
        id=uuid4(),
        sequence=5,
        event_type=EventType.ANALYSIS_EVIDENCE,
        details=(
            ("kind", "QUESTION"),
            ("start", 2),
            ("end", len(text)),
            ("quote", text[2:]),
            ("source", "semantic"),
            ("confidence", 72),
            ("accepted", False),
            ("value", "hidden fact key"),
        ),
    )
    replay = replace(
        replay, turns=(turn, replay.turns[1]), events=(*replay.events, analysis, evidence)
    )
    projected = report_turns(replay)[0]
    assert [item.label for item in projected.annotations] == [
        "Pregunta abierta",
        "Pregunta enfocada",
        "Pregunta",
    ]
    annotation = projected.annotations[-1]
    assert annotation.quote == "¿Cómo gestionáis esto?" and annotation.start == 2
    assert not annotation.accepted and annotation.confidence == 72
    assert "private prompt" not in str(projected) and "hidden fact key" not in str(projected)
    assert any(item.label == "Pregunta abierta" for item in report_timeline(replay, sealed))


@pytest.mark.parametrize("start,end,quote", [(0, 3, "false"), (-1, 4, "test"), (True, 5, "test")])
def test_invalid_evidence_is_never_presented_as_a_citation(
    start: int,
    end: int,
    quote: str,
) -> None:
    replay, _ = completed_replay()
    turn = replay.turns[0]
    evidence = SimulationEvent(
        uuid4(),
        turn.organization_id,
        turn.simulation_id,
        turn.branch_id,
        4,
        EventType.ANALYSIS_EVIDENCE,
        NOW,
        10,
        turn.id,
        (("start", start), ("end", end), ("quote", quote)),
    )
    assert report_turns(replace(replay, events=(evidence,)))[0].annotations == ()


def test_state_series_uses_latest_confirmed_snapshot_per_effective_turn() -> None:
    replay, _ = completed_replay()
    initial = replay.snapshots[0]
    first = replace(
        initial,
        id=uuid4(),
        revision=2,
        turn_index=2,
        event_sequence=3,
        state=replace(initial.state, interest=65, trust=70, active_seconds=10),
    )
    final = replace(first, id=uuid4(), revision=3, state=replace(first.state, interest=55))
    points = state_points(replace(replay, snapshots=(final, initial, first)))
    assert len(points) == 2 and points[0].turn_id is None
    assert points[1].turn_id == replay.turns[1].id
    assert points[1].interest == 55 and points[1].trust == 70


def test_discarded_suffix_never_enters_transcript_timeline_or_state_graph() -> None:
    replay, sealed = completed_replay()
    parent = replay.branches[0]
    child = SimulationBranch(
        uuid4(),
        replay.simulation.organization_id,
        replay.simulation.id,
        BranchStatus.CLOSED,
        NOW,
        parent.id,
        replay.snapshots[0].id,
        0,
        replay.snapshots[0].event_sequence,
    )
    discarded_snapshot = replace(
        replay.snapshots[0],
        id=uuid4(),
        revision=2,
        turn_index=2,
        event_sequence=3,
        state=replace(replay.simulation.state, interest=1),
    )
    full = replace(
        replay,
        simulation=replace(
            replay.simulation,
            active_branch_id=child.id,
            turn_index=0,
            event_sequence=replay.snapshots[0].event_sequence + 1,
        ),
        branches=(replace(parent, status=BranchStatus.DISCARDED), child),
        snapshots=(*replay.snapshots, discarded_snapshot),
    )
    effective: SimulationReplay = effective_replay(full)
    assert report_turns(effective) == ()
    assert all(item.turn_id is None for item in report_timeline(effective, sealed))
    assert len(state_points(effective)) == 1 and state_points(effective)[0].interest != 1
