"""Tenant-scoped persistence for deterministic simulations and replay."""

from dataclasses import replace
from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.coaching.domain.engine import CoachingChange
from app.coaching.domain.models import CoachAction, CoachCommand, CoachIntervention
from app.coaching.infrastructure.serialization import intervention_from_row, intervention_values
from app.coaching.infrastructure.tables import coach_interventions, coaching_commands
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.organizations.infrastructure.tables import memberships
from app.shared.errors import Conflict
from app.shared.persistence.context import set_context
from app.simulations.domain.models import (
    BranchStatus,
    CommandStatus,
    Simulation,
    SimulationEnd,
    SimulationReplay,
    SimulationSnapshot,
    SimulationStart,
    SimulationStatus,
    SimulationStep,
    StoredCommand,
    TurnLease,
    TurnReceipt,
)
from app.simulations.infrastructure.serialization import (
    branch_from_row,
    command_from_row,
    event_from_row,
    event_values,
    fact_from_row,
    fact_values,
    receipt_to_data,
    simulation_from_row,
    simulation_values,
    snapshot_from_row,
    snapshot_values,
    turn_from_row,
    turn_values,
)
from app.simulations.infrastructure.tables import (
    discovered_facts,
    simulation_branches,
    simulation_commands,
    simulation_events,
    simulation_state_snapshots,
    simulation_turn_leases,
    simulation_turns,
    simulations,
)


class SqlSimulations:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def set_context(self, context: OrganizationContext) -> None:
        membership_id = await self._session.scalar(
            select(memberships.c.id).where(
                memberships.c.organization_id == context.organization_id,
                memberships.c.user_id == context.user_id,
                memberships.c.active,
            )
        )
        await set_context(
            self._session,
            user_id=str(context.user_id),
            organization_id=str(context.organization_id),
            membership_id=str(membership_id) if membership_id else "",
            can_practice_simulations=str(
                Permission.SIMULATION_PRACTICE in context.permissions
            ).lower(),
            can_read_own_simulations=str(
                Permission.SIMULATION_READ_OWN in context.permissions
            ).lower(),
            can_read_team_analytics="false",
            can_read_team_reports="false",
            team_report_participant_id="",
            can_manage_assignments="false",
        )

    async def add_start(self, start: SimulationStart) -> None:
        values = simulation_values(start.simulation)
        await self._session.execute(insert(simulations).values(**values))
        await self._session.execute(
            insert(simulation_branches).values(
                id=start.branch.id,
                organization_id=start.branch.organization_id,
                simulation_id=start.branch.simulation_id,
                status=start.branch.status.value,
                created_at=start.branch.created_at,
            )
        )
        await self._session.execute(
            insert(simulation_state_snapshots).values(**snapshot_values(start.snapshot))
        )
        await self._session.execute(
            insert(simulation_events), [event_values(item) for item in start.events]
        )

    async def get(
        self,
        organization_id: UUID,
        simulation_id: UUID,
        *,
        for_update: bool = False,
    ) -> Simulation | None:
        statement = select(simulations).where(
            simulations.c.organization_id == organization_id,
            simulations.c.id == simulation_id,
        )
        if for_update:
            statement = statement.with_for_update()
        row = (await self._session.execute(statement)).mappings().one_or_none()
        if row is None:
            return None
        simulation = simulation_from_row(row)
        lease = await self.get_lease(organization_id, simulation_id)
        if lease is not None:
            simulation = replace(
                simulation, clock_paused_at=lease.started_at, clock_pause_until=lease.expires_at
            )
        return simulation

    async def get_lease(self, organization_id: UUID, simulation_id: UUID) -> TurnLease | None:
        row = (
            (
                await self._session.execute(
                    select(simulation_turn_leases).where(
                        simulation_turn_leases.c.organization_id == organization_id,
                        simulation_turn_leases.c.simulation_id == simulation_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        return TurnLease(
            cast(UUID, row["id"]),
            organization_id,
            simulation_id,
            cast(UUID, row["command_id"]),
            str(row["input_hash"]),
            int(row["expected_revision"]),
            cast(datetime, row["started_at"]),
            cast(datetime, row["expires_at"]),
        )

    async def reserve_turn(self, lease: TurnLease) -> None:
        await self._session.execute(
            insert(simulation_turn_leases).values(
                id=lease.id,
                organization_id=lease.organization_id,
                simulation_id=lease.simulation_id,
                command_id=lease.command_id,
                input_hash=lease.input_hash,
                expected_revision=lease.expected_revision,
                started_at=lease.started_at,
                expires_at=lease.expires_at,
            )
        )

    async def release_turn(self, lease: TurnLease, now: datetime) -> None:
        removed = await self._session.scalar(
            delete(simulation_turn_leases)
            .where(
                simulation_turn_leases.c.organization_id == lease.organization_id,
                simulation_turn_leases.c.simulation_id == lease.simulation_id,
                simulation_turn_leases.c.id == lease.id,
            )
            .returning(simulation_turn_leases.c.id)
        )
        if removed is not None:
            paused = max(0, (min(now, lease.expires_at) - lease.started_at).total_seconds())
            await self._session.execute(
                update(simulations)
                .where(
                    simulations.c.organization_id == lease.organization_id,
                    simulations.c.id == lease.simulation_id,
                )
                .values(excluded_seconds=simulations.c.excluded_seconds + paused)
            )

    async def get_command(
        self,
        organization_id: UUID,
        simulation_id: UUID,
        client_command_id: UUID,
    ) -> StoredCommand | None:
        row = (
            (
                await self._session.execute(
                    select(simulation_commands).where(
                        simulation_commands.c.organization_id == organization_id,
                        simulation_commands.c.simulation_id == simulation_id,
                        simulation_commands.c.id == client_command_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return command_from_row(row) if row is not None else None

    async def save_step(
        self,
        step: SimulationStep,
        client_command_id: UUID,
        input_hash: str,
        expected_revision: int,
        sdr_text: str,
        receipt: TurnReceipt,
        completed_at: datetime,
    ) -> None:
        current = step.simulation
        values = simulation_values(current)
        for key in (
            "id",
            "organization_id",
            "scenario_version_id",
            "participant_membership_id",
            "seed",
            "pain_hypothesis",
            "engine_version",
            "started_at",
        ):
            del values[key]
        result = await self._session.execute(
            update(simulations)
            .where(
                simulations.c.organization_id == current.organization_id,
                simulations.c.id == current.id,
                simulations.c.revision == expected_revision,
            )
            .values(**values)
            .returning(simulations.c.id)
        )
        if result.scalar_one_or_none() is None:
            raise Conflict("La simulación ha avanzado en otra sesión.")
        await self._session.execute(
            insert(simulation_commands).values(
                id=client_command_id,
                organization_id=current.organization_id,
                simulation_id=current.id,
                branch_id=current.active_branch_id,
                input_hash=input_hash,
                expected_revision=expected_revision,
                status=CommandStatus.COMPLETED.value,
                sdr_text=sdr_text,
                receipt=receipt_to_data(receipt),
                created_at=completed_at,
                completed_at=completed_at,
            )
        )
        await self._session.execute(
            insert(simulation_state_snapshots).values(**snapshot_values(step.snapshot))
        )
        await self._session.execute(
            insert(simulation_turns), [turn_values(item) for item in step.turns]
        )
        await self._session.execute(
            insert(simulation_events), [event_values(item) for item in step.events]
        )
        if step.discovered_facts:
            await self._session.execute(
                insert(discovered_facts), [fact_values(item) for item in step.discovered_facts]
            )
        if step.intervention is not None:
            await self._session.execute(
                insert(coach_interventions).values(**intervention_values(step.intervention))
            )
        if current.status is SimulationStatus.ENDED:
            await self._session.execute(
                update(simulation_branches)
                .where(
                    simulation_branches.c.organization_id == current.organization_id,
                    simulation_branches.c.simulation_id == current.id,
                    simulation_branches.c.id == current.active_branch_id,
                )
                .values(status=BranchStatus.CLOSED.value)
            )

    async def save_end(self, ending: SimulationEnd, expected_revision: int) -> None:
        current = ending.simulation
        values = simulation_values(current)
        for key in (
            "id",
            "organization_id",
            "scenario_version_id",
            "participant_membership_id",
            "seed",
            "pain_hypothesis",
            "engine_version",
            "started_at",
        ):
            del values[key]
        result = await self._session.execute(
            update(simulations)
            .where(
                simulations.c.organization_id == current.organization_id,
                simulations.c.id == current.id,
                simulations.c.revision == expected_revision,
            )
            .values(**values)
            .returning(simulations.c.id)
        )
        if result.scalar_one_or_none() is None:
            raise Conflict("La simulación ha avanzado en otra sesión.")
        await self._session.execute(
            insert(simulation_state_snapshots).values(**snapshot_values(ending.snapshot))
        )
        await self._session.execute(
            insert(simulation_events), [event_values(item) for item in ending.events]
        )
        await self._session.execute(
            update(simulation_branches)
            .where(
                simulation_branches.c.organization_id == current.organization_id,
                simulation_branches.c.simulation_id == current.id,
                simulation_branches.c.id == current.active_branch_id,
            )
            .values(status=BranchStatus.CLOSED.value)
        )

    async def replay(self, organization_id: UUID, simulation_id: UUID) -> SimulationReplay | None:
        simulation = await self.get(organization_id, simulation_id)
        if simulation is None:
            return None
        turn_rows = (
            (
                await self._session.execute(
                    select(simulation_turns)
                    .where(
                        simulation_turns.c.organization_id == organization_id,
                        simulation_turns.c.simulation_id == simulation_id,
                    )
                    .order_by(simulation_turns.c.turn_index)
                )
            )
            .mappings()
            .all()
        )
        event_rows = (
            (
                await self._session.execute(
                    select(simulation_events)
                    .where(
                        simulation_events.c.organization_id == organization_id,
                        simulation_events.c.simulation_id == simulation_id,
                    )
                    .order_by(simulation_events.c.sequence)
                )
            )
            .mappings()
            .all()
        )
        snapshot_rows = (
            (
                await self._session.execute(
                    select(simulation_state_snapshots)
                    .where(
                        simulation_state_snapshots.c.organization_id == organization_id,
                        simulation_state_snapshots.c.simulation_id == simulation_id,
                    )
                    .order_by(
                        simulation_state_snapshots.c.revision,
                        simulation_state_snapshots.c.created_at,
                        simulation_state_snapshots.c.id,
                    )
                )
            )
            .mappings()
            .all()
        )
        fact_rows = (
            (
                await self._session.execute(
                    select(discovered_facts)
                    .where(
                        discovered_facts.c.organization_id == organization_id,
                        discovered_facts.c.simulation_id == simulation_id,
                    )
                    .order_by(discovered_facts.c.created_at, discovered_facts.c.id)
                )
            )
            .mappings()
            .all()
        )
        branch_rows = (
            (
                await self._session.execute(
                    select(simulation_branches)
                    .where(
                        simulation_branches.c.organization_id == organization_id,
                        simulation_branches.c.simulation_id == simulation_id,
                    )
                    .order_by(simulation_branches.c.created_at, simulation_branches.c.id)
                )
            )
            .mappings()
            .all()
        )
        intervention_rows = (
            (
                await self._session.execute(
                    select(coach_interventions)
                    .where(
                        coach_interventions.c.organization_id == organization_id,
                        coach_interventions.c.simulation_id == simulation_id,
                    )
                    .order_by(coach_interventions.c.created_at, coach_interventions.c.id)
                )
            )
            .mappings()
            .all()
        )
        return SimulationReplay(
            simulation,
            tuple(turn_from_row(row) for row in turn_rows),
            tuple(event_from_row(row) for row in event_rows),
            tuple(snapshot_from_row(row) for row in snapshot_rows),
            tuple(fact_from_row(row) for row in fact_rows),
            tuple(branch_from_row(row) for row in branch_rows),
            tuple(intervention_from_row(row) for row in intervention_rows),
        )

    async def get_coach_command(
        self, organization_id: UUID, simulation_id: UUID, command_id: UUID
    ) -> CoachCommand | None:
        row = (
            (
                await self._session.execute(
                    select(coaching_commands).where(
                        coaching_commands.c.organization_id == organization_id,
                        coaching_commands.c.simulation_id == simulation_id,
                        coaching_commands.c.id == command_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return (
            CoachCommand(
                cast(UUID, row["id"]),
                str(row["input_hash"]),
                int(row["revision"]),
                cast(UUID, row["branch_id"]),
                CoachAction(str(row["action"])),
            )
            if row
            else None
        )

    async def get_intervention(
        self, organization_id: UUID, simulation_id: UUID, intervention_id: UUID
    ) -> CoachIntervention | None:
        row = (
            (
                await self._session.execute(
                    select(coach_interventions).where(
                        coach_interventions.c.organization_id == organization_id,
                        coach_interventions.c.simulation_id == simulation_id,
                        coach_interventions.c.id == intervention_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return intervention_from_row(row) if row else None

    async def get_snapshot(
        self, organization_id: UUID, simulation_id: UUID, snapshot_id: UUID
    ) -> SimulationSnapshot | None:
        row = (
            (
                await self._session.execute(
                    select(simulation_state_snapshots).where(
                        simulation_state_snapshots.c.organization_id == organization_id,
                        simulation_state_snapshots.c.simulation_id == simulation_id,
                        simulation_state_snapshots.c.id == snapshot_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return snapshot_from_row(row) if row else None

    async def save_coaching(
        self, change: CoachingChange, expected_revision: int, now: datetime
    ) -> None:
        current = change.simulation
        if change.resolved_intervention is not None:
            intervention = change.resolved_intervention
            resolved = await self._session.scalar(
                update(coach_interventions)
                .where(
                    coach_interventions.c.id == intervention.id,
                    coach_interventions.c.organization_id == current.organization_id,
                    coach_interventions.c.simulation_id == current.id,
                    coach_interventions.c.resolved_at.is_(None),
                )
                .values(
                    resolved_at=intervention.resolved_at,
                    resolution=intervention.resolution.value if intervention.resolution else None,
                )
                .returning(coach_interventions.c.id)
            )
            if resolved is None:
                raise Conflict("La intervención ya se ha resuelto.")
        if change.archive_snapshot is not None:
            await self._session.execute(
                insert(simulation_state_snapshots).values(
                    **snapshot_values(change.archive_snapshot)
                )
            )
        if change.branch is not None:
            branch = change.branch
            await self._session.execute(
                update(simulation_branches)
                .where(
                    simulation_branches.c.id == branch.parent_branch_id,
                    simulation_branches.c.organization_id == current.organization_id,
                    simulation_branches.c.simulation_id == current.id,
                )
                .values(status=BranchStatus.DISCARDED.value)
            )
            await self._session.execute(
                insert(simulation_branches).values(
                    id=branch.id,
                    organization_id=branch.organization_id,
                    simulation_id=branch.simulation_id,
                    status=branch.status.value,
                    created_at=branch.created_at,
                    parent_branch_id=branch.parent_branch_id,
                    fork_snapshot_id=branch.fork_snapshot_id,
                    inherited_turn_index=branch.inherited_turn_index,
                    inherited_event_sequence=branch.inherited_event_sequence,
                )
            )
        values = simulation_values(current)
        for key in (
            "id",
            "organization_id",
            "scenario_version_id",
            "participant_membership_id",
            "seed",
            "pain_hypothesis",
            "engine_version",
            "started_at",
        ):
            del values[key]
        saved = await self._session.scalar(
            update(simulations)
            .where(
                simulations.c.id == current.id,
                simulations.c.organization_id == current.organization_id,
                simulations.c.revision == expected_revision,
            )
            .values(**values)
            .returning(simulations.c.id)
        )
        if saved is None:
            raise Conflict("La llamada ha avanzado en otra sesión.")
        await self._session.execute(
            insert(simulation_events), [event_values(event) for event in change.events]
        )
        await self._session.execute(
            insert(coaching_commands).values(
                id=change.command.id,
                organization_id=current.organization_id,
                simulation_id=current.id,
                branch_id=current.active_branch_id,
                input_hash=change.command.input_hash,
                revision=change.command.revision,
                action=change.command.action.value,
                created_at=now,
            )
        )
