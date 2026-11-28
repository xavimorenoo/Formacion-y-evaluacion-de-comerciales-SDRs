from datetime import datetime
from uuid import UUID

from app.evaluations.application.ports import EvaluationJob, EvaluationRepository
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission
from app.shared.errors import Conflict, ResourceNotFound
from app.simulations.application.ports import SimulationRepository
from app.simulations.domain.models import SimulationStatus


class EvaluationService:
    def __init__(
        self,
        evaluations: EvaluationRepository,
        simulations: SimulationRepository,
        organizations: OrganizationRepository,
    ) -> None:
        self._evaluations = evaluations
        self._simulations = simulations
        self._access = OrganizationAccess(organizations)

    async def get(self, actor: UUID, organization: UUID, simulation: UUID) -> EvaluationJob | None:
        await self._authorize(actor, organization, simulation)
        return await self._evaluations.find(organization, simulation)

    async def request(
        self, actor: UUID, organization: UUID, simulation: UUID, now: datetime
    ) -> EvaluationJob:
        await self._authorize(actor, organization, simulation)
        replay = await self._simulations.replay(organization, simulation)
        if replay is None:
            raise ResourceNotFound("La llamada no está disponible.")
        if (
            replay.simulation.status is not SimulationStatus.ENDED
            or replay.simulation.coach_intervention_id
        ):
            raise Conflict("Finaliza la llamada y resuelve el coach antes de evaluarla.")
        job = await self._evaluations.request(replay, now)
        return job

    async def _authorize(self, actor: UUID, organization: UUID, simulation: UUID) -> None:
        context = await self._access.authorize(actor, organization, Permission.SIMULATION_READ_OWN)
        await self._simulations.set_context(context)
        if await self._simulations.get(organization, simulation, for_update=True) is None:
            raise ResourceNotFound("La llamada no está disponible.")
