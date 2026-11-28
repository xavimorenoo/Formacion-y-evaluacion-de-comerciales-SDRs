"""Authorize a closed call and project its immutable, effective history."""

from uuid import UUID

from app.evaluations.application.ports import EvaluationRepository
from app.evaluations.domain.report import (
    PostCallReport,
    ReportCoach,
    ReportEvaluation,
    state_points,
)
from app.evaluations.domain.report_events import report_timeline, report_turns
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.scenarios.application.ports import ScenarioRepository
from app.shared.errors import Conflict, ResourceNotFound
from app.simulations.application.ports import SimulationRepository
from app.simulations.domain.lineage import effective_replay
from app.simulations.domain.models import SimulationReplay, SimulationStatus


class PostCallReports:
    def __init__(
        self,
        simulations: SimulationRepository,
        scenarios: ScenarioRepository,
        evaluations: EvaluationRepository,
        organizations: OrganizationRepository,
    ) -> None:
        self._simulations = simulations
        self._scenarios = scenarios
        self._evaluations = evaluations
        self._access = OrganizationAccess(organizations)

    async def get(self, actor: UUID, organization: UUID, simulation: UUID) -> PostCallReport:
        context = await self._access.authorize(actor, organization, Permission.SIMULATION_READ_OWN)
        await self._simulations.set_context(context)
        replay = await self._simulations.replay(organization, simulation)
        if replay is None:
            raise ResourceNotFound("La llamada no está disponible.")
        return await self.project(context, replay)

    async def project(
        self, context: OrganizationContext, replay: SimulationReplay
    ) -> PostCallReport:
        """Internal projection after the caller has authorized and loaded its scoped replay."""
        organization, simulation = context.organization_id, replay.simulation.id
        current = replay.simulation
        if current.status is not SimulationStatus.ENDED or current.coach_intervention_id:
            raise Conflict("Finaliza la llamada y resuelve el coach antes de abrir el informe.")
        await self._scenarios.set_context(context)
        version = await self._scenarios.get_version(organization, current.scenario_version_id)
        if version is None:
            raise ResourceNotFound("La versión del escenario no está disponible.")
        scenario = await self._scenarios.get_scenario(organization, version.scenario_id)
        if scenario is None:
            raise ResourceNotFound("El escenario no está disponible.")
        job = await self._evaluations.find(organization, simulation)
        if job is not None and (
            job.organization_id != organization
            or job.simulation_id != simulation
            or job.branch_id != current.active_branch_id
            or job.final_revision != current.revision
            or job.scenario_version_id != version.id
            or (
                job.result is not None
                and (
                    job.result.simulation_id != simulation
                    or job.result.rubric_version != job.rubric_version
                    or job.result.branch_id != current.active_branch_id
                    or job.result.final_revision != current.revision
                    or job.result.scenario_content_hash != version.content_hash
                )
            )
        ):
            raise Conflict("La evaluación no corresponde al cierre de esta llamada.")
        effective = effective_replay(replay)
        assert current.ended_at is not None and current.outcome is not None
        return PostCallReport(
            current.id,
            organization,
            current.active_branch_id,
            scenario.title,
            version.number,
            version.public_brief.company_name,
            version.public_brief.prospect_name,
            current.pain_hypothesis,
            current.started_at,
            current.ended_at,
            current.outcome,
            report_turns(effective),
            report_timeline(effective, version),
            state_points(effective),
            tuple(
                ReportCoach(
                    item.id,
                    item.turn_id,
                    item.trigger,
                    item.explanation,
                    item.recommendation,
                    item.quote,
                    item.resolution,
                )
                for item in effective.interventions
            ),
            len(replay.turns) - len(effective.turns),
            len(replay.interventions) - len(effective.interventions),
            ReportEvaluation(job.id, job.status.value, job.attempts, job.error_code, job.result)
            if job
            else None,
            scenario_version_id=version.id,
        )
