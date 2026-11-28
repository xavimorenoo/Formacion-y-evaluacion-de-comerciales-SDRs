from datetime import datetime
from uuid import UUID

from app.analytics.domain.team import PeerComparison
from app.analytics.domain.team_progress import peer_comparisons
from app.evaluations.application.ports import EvaluationRepository
from app.evaluations.application.report import PostCallReports
from app.evaluations.domain.report import PostCallReport
from app.hiring.application.service import HiringService
from app.hiring.domain.models import ResultsPolicy
from app.shared.errors import AccessDenied, Conflict, InvalidInput, ResourceNotFound
from app.simulations.domain.models import SimulationStatus


class HiringReports:
    def __init__(
        self, hiring: HiringService, reports: PostCallReports, evaluations: EvaluationRepository
    ) -> None:
        self.hiring, self.reports, self.evaluations = hiring, reports, evaluations

    async def get(
        self,
        actor: UUID,
        organization: UUID,
        assessment: UUID,
        simulation: UUID,
        now: datetime,
        *,
        candidate: bool = False,
    ) -> PostCallReport:
        if candidate:
            context, item = await self.hiring.candidate(actor, organization, assessment, now)
            view = await self.hiring.required_view(organization, assessment)
            if (
                item.results_policy is ResultsPolicy.WITHHELD
                or len(view.slots) not in (2, 3)
                or any(slot.status != "ENDED" for slot in view.slots)
            ):
                raise AccessDenied("Los resultados no están disponibles para el candidato.")
        else:
            context = await self.hiring.manager(actor, organization)
        target = await self.hiring.hiring.for_simulation(organization, simulation)
        if target is None or target[0].id != assessment:
            raise ResourceNotFound("El informe no pertenece a esta batería.")
        await self.hiring.hiring.scope(context, target[1], report=True)
        await self.hiring.simulations.set_context(context)
        replay = await self.hiring.simulations.replay(organization, simulation)
        if replay is None:
            raise ResourceNotFound("El informe no está disponible.")
        return await self.reports.project(context, replay)

    async def evaluate(
        self, actor: UUID, organization: UUID, assessment: UUID, now: datetime
    ) -> int:
        context = await self.hiring.manager(actor, organization)
        view = await self.hiring.required_view(organization, assessment)
        completed = 0
        for entry in view.slots:
            if entry.simulation_id is None or entry.status != "ENDED":
                continue
            slot = await self.hiring.hiring.slot(organization, assessment, entry.id)
            assert slot is not None
            await self.hiring.hiring.scope(context, slot, report=True)
            await self.hiring.simulations.set_context(context)
            replay = await self.hiring.simulations.replay(organization, entry.simulation_id)
            if (
                replay is None
                or replay.simulation.status is not SimulationStatus.ENDED
                or replay.simulation.coach_intervention_id
            ):
                raise Conflict("La prueba no está cerrada.")
            await self.evaluations.request(replay, now)
            completed += 1
        return completed

    async def compare(
        self, actor: UUID, organization: UUID, selected: tuple[UUID, ...]
    ) -> tuple[PeerComparison, ...]:
        if not 2 <= len(selected) <= 20 or len(set(selected)) != len(selected):
            raise InvalidInput("Selecciona entre dos y veinte baterías distintas.")
        await self.hiring.manager(actor, organization)
        for assessment in selected:
            await self.hiring.required_view(organization, assessment)
        return peer_comparisons(await self.hiring.hiring.comparison_entries(organization, selected))
