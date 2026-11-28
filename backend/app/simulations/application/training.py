"""Safe, public projections used before a simulation starts."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission
from app.scenarios.application.ports import ScenarioRepository
from app.scenarios.domain.models import DifficultySettings, PublicBrief, Scenario, ScenarioVersion
from app.shared.errors import ResourceNotFound


@dataclass(frozen=True, slots=True)
class PracticeBriefing:
    scenario_id: UUID
    scenario_version_id: UUID
    version_number: int
    title: str
    description: str
    public_brief: PublicBrief
    difficulty: DifficultySettings
    published_at: datetime


class TrainingCatalog:
    """Projects sealed scenarios without exposing the private simulation package."""

    def __init__(
        self,
        scenarios: ScenarioRepository,
        organizations: OrganizationRepository,
    ) -> None:
        self._scenarios = scenarios
        self._access = OrganizationAccess(organizations)

    async def catalog(self, actor: UUID, organization_id: UUID) -> tuple[PracticeBriefing, ...]:
        await self._authorize(actor, organization_id)
        scenarios = await self._scenarios.list_scenarios(organization_id)
        entries: list[PracticeBriefing] = []
        for scenario in scenarios:
            if scenario.archived_at is not None:
                continue
            version = await self._latest(organization_id, scenario)
            if version is not None:
                entries.append(_briefing(scenario, version))
        return tuple(sorted(entries, key=lambda item: (item.title.casefold(), item.scenario_id)))

    async def briefing(
        self,
        actor: UUID,
        organization_id: UUID,
        scenario_id: UUID,
        version_id: UUID | None = None,
    ) -> PracticeBriefing:
        await self._authorize(actor, organization_id)
        scenario = await self._scenarios.get_scenario(organization_id, scenario_id)
        if scenario is None or scenario.archived_at is not None:
            raise ResourceNotFound("El escenario de práctica no está disponible.")
        version = (
            await self._scenarios.get_version(organization_id, version_id)
            if version_id
            else await self._latest(organization_id, scenario)
        )
        if version is not None and version.scenario_id != scenario_id:
            raise ResourceNotFound("La versión no pertenece a este escenario.")
        if version is None:
            raise ResourceNotFound("El escenario todavía no tiene una versión publicada.")
        return _briefing(scenario, version)

    async def _authorize(self, actor: UUID, organization_id: UUID) -> None:
        context = await self._access.authorize(
            actor, organization_id, Permission.SIMULATION_PRACTICE
        )
        await self._scenarios.set_context(context)

    async def _latest(self, organization_id: UUID, scenario: Scenario) -> ScenarioVersion | None:
        versions = await self._scenarios.list_versions(organization_id, scenario.id)
        if not versions:
            return None
        return await self._scenarios.get_version(organization_id, versions[0].id)


def _briefing(scenario: Scenario, version: ScenarioVersion) -> PracticeBriefing:
    return PracticeBriefing(
        scenario.id,
        version.id,
        version.number,
        scenario.title,
        scenario.description,
        version.public_brief,
        version.difficulty,
        version.published_at,
    )
