"""Select the effective prefix through branch ancestry, without copying history."""

from dataclasses import replace
from uuid import UUID

from app.shared.errors import Conflict
from app.simulations.domain.models import SimulationReplay


def effective_replay(replay: SimulationReplay) -> SimulationReplay:
    if not replay.branches:
        return replay
    branches = {branch.id: branch for branch in replay.branches}
    limits: dict[UUID, tuple[int, int]] = {}
    identifier = replay.simulation.active_branch_id
    turns, events = replay.simulation.turn_index, replay.simulation.event_sequence
    while True:
        if identifier in limits or identifier not in branches:
            raise Conflict("El linaje de la simulación no es válido.")
        branch = branches[identifier]
        limits[identifier] = (turns, events)
        if branch.parent_branch_id is None:
            break
        turns = min(turns, branch.inherited_turn_index)
        events = min(events, branch.inherited_event_sequence)
        identifier = branch.parent_branch_id
    selected_turns = tuple(
        sorted(
            (
                turn
                for turn in replay.turns
                if turn.branch_id in limits and turn.turn_index <= limits[turn.branch_id][0]
            ),
            key=lambda turn: turn.turn_index,
        )
    )
    turn_ids = {turn.id for turn in selected_turns}
    return replace(
        replay,
        turns=selected_turns,
        events=tuple(
            event
            for event in replay.events
            if event.branch_id in limits and event.sequence <= limits[event.branch_id][1]
        ),
        snapshots=tuple(
            snapshot
            for snapshot in replay.snapshots
            if snapshot.branch_id in limits
            and snapshot.event_sequence <= limits[snapshot.branch_id][1]
        ),
        discovered_facts=tuple(
            fact for fact in replay.discovered_facts if fact.prospect_turn_id in turn_ids
        ),
        interventions=tuple(
            intervention
            for intervention in replay.interventions
            if intervention.turn_id in turn_ids
        ),
    )
