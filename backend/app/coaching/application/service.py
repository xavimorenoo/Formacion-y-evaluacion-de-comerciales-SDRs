"""Authorize each coaching action and commit one immutable command result."""

import json
from datetime import datetime
from uuid import UUID

from app.coaching.application.ports import CoachingRepository
from app.coaching.domain.engine import change_mode, resume, rewind
from app.coaching.domain.models import CoachAction, CoachCommand, CoachMode
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission
from app.shared.errors import Conflict, InvalidInput, ResourceNotFound
from app.simulations.application.ports import SimulationRepository
from app.simulations.domain.models import command_hash


class CoachingService:
    def __init__(
        self,
        simulations: SimulationRepository,
        coaching: CoachingRepository,
        organizations: OrganizationRepository,
    ) -> None:
        self._simulations = simulations
        self._coaching = coaching
        self._organizations = organizations
        self._access = OrganizationAccess(organizations)

    async def act(
        self,
        actor: UUID,
        organization_id: UUID,
        simulation_id: UUID,
        command_id: UUID,
        expected_revision: int,
        action: CoachAction,
        now: datetime,
        intervention_id: UUID | None = None,
        mode: CoachMode | None = None,
    ) -> CoachCommand:
        if (action is CoachAction.MODE) != (mode is not None):
            raise InvalidInput("El cambio de modo necesita ON u OFF.")
        if action is not CoachAction.MODE and intervention_id is None:
            raise InvalidInput("Selecciona la intervención pendiente.")
        context = await self._access.authorize(
            actor, organization_id, Permission.SIMULATION_PRACTICE
        )
        await self._simulations.set_context(context)
        digest = command_hash(
            expected_revision,
            json.dumps(
                {
                    "action": action.value,
                    "mode": mode.value if mode else None,
                    "intervention_id": str(intervention_id) if intervention_id else None,
                },
                sort_keys=True,
            ),
        )
        current = await self._simulations.get(organization_id, simulation_id, for_update=True)
        if current is None:
            raise ResourceNotFound("La simulación no está disponible.")
        existing = await self._coaching.get_coach_command(
            organization_id, simulation_id, command_id
        )
        if existing is not None:
            if existing.input_hash != digest:
                raise Conflict("El identificador del comando ya tiene otro contenido.")
            return existing
        if current.revision != expected_revision:
            raise Conflict("La llamada ha avanzado. Recupera su estado antes de continuar.")
        lease = await self._simulations.get_lease(organization_id, simulation_id)
        if lease is not None:
            if lease.expires_at > now:
                raise Conflict("Espera a que termine el turno antes de usar el coach.")
            await self._simulations.release_turn(lease, now)
            refreshed = await self._simulations.get(organization_id, simulation_id)
            if refreshed is None:
                raise ResourceNotFound("La simulación no está disponible.")
            current = refreshed
        if current.coach_intervention_id is None:
            if action is not CoachAction.MODE or mode is None or intervention_id is not None:
                raise Conflict("No hay una intervención pendiente.")
            change = change_mode(current, mode, command_id, digest, now)
        else:
            if intervention_id != current.coach_intervention_id:
                raise Conflict("La intervención ya no está pendiente.")
            intervention = await self._coaching.get_intervention(
                organization_id,
                simulation_id,
                intervention_id,
            )
            if intervention is None:
                raise ResourceNotFound("La intervención no está disponible.")
            if action is CoachAction.REWIND:
                snapshot = await self._coaching.get_snapshot(
                    organization_id,
                    simulation_id,
                    intervention.snapshot_id,
                )
                if snapshot is None:
                    raise ResourceNotFound("El snapshot no está disponible.")
                change = rewind(current, intervention, snapshot, command_id, digest, now)
            elif action is CoachAction.CONTINUE or (
                action is CoachAction.MODE and mode is CoachMode.OFF
            ):
                change = resume(current, intervention, command_id, digest, now, mode)
            else:
                raise Conflict("Continúa o reintenta antes de activar otro modo.")
        await self._coaching.save_coaching(change, expected_revision, now)
        await self._organizations.audit(
            organization_id, actor, f"coaching.{action.value.lower()}", simulation_id
        )
        return change.command
