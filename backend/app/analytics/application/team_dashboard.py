from dataclasses import replace
from uuid import UUID

from app.analytics.application.dashboard import load_dashboard, validate_filters
from app.analytics.application.ports import DashboardClock
from app.analytics.application.team_ports import TeamAnalytics
from app.analytics.domain.models import PAGE_SIZE, SAMPLE_LIMIT, DashboardFilter
from app.analytics.domain.team import SdrDetail, TeamDashboard
from app.analytics.domain.team_progress import peer_comparisons, scenario_analytics, team_series
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission
from app.shared.errors import InvalidInput, ResourceNotFound


class ReadTeamDashboard:
    def __init__(
        self,
        repository: TeamAnalytics,
        organizations: OrganizationRepository,
        clock: DashboardClock,
    ) -> None:
        self._repository, self._clock = repository, clock
        self._access = OrganizationAccess(organizations)

    async def get(
        self,
        actor: UUID,
        organization: UUID,
        filters: DashboardFilter,
        search: str = "",
        assignment_page: int = 1,
    ) -> TeamDashboard:
        validate_filters(filters, self._clock)
        if len(search) > 100 or not 1 <= assignment_page <= 10000:
            raise InvalidInput("Revisa el nombre o la página seleccionada.")
        context = await self._access.authorize(actor, organization, Permission.ANALYTICS_READ_TEAM)
        await self._repository.set_context(context)
        search = search.strip()
        total = await self._repository.count(organization, filters, search)
        sample = await self._repository.attempts(organization, filters, search)
        members = await self._repository.members(organization, filters, search)
        members = tuple(
            replace(
                item,
                sampled_evaluations=sum(
                    entry.member.id == item.member.id and entry.attempt.result is not None
                    for entry in sample
                ),
            )
            for item in members
        )
        versions = await self._repository.versions(organization)
        return TeamDashboard(
            filters.since,
            filters.until,
            total,
            len(sample),
            SAMPLE_LIMIT,
            total > SAMPLE_LIMIT,
            await self._repository.member_count(organization, search),
            filters.page,
            PAGE_SIZE,
            members,
            team_series(sample),
            peer_comparisons(sample),
            scenario_analytics(sample),
            await self._repository.assignments(organization, search, assignment_page),
            await self._repository.assignment_count(organization, search),
            assignment_page,
            versions[:200],
            len(versions) > 200,
        )

    async def detail(
        self, actor: UUID, organization: UUID, participant: UUID, filters: DashboardFilter
    ) -> SdrDetail:
        validate_filters(filters, self._clock)
        context = await self._access.authorize(actor, organization, Permission.ANALYTICS_READ_TEAM)
        await self._repository.set_context(context)
        member = await self._repository.member(organization, participant)
        if member is None:
            raise ResourceNotFound("El SDR no está disponible en este equipo.")
        reader = await self._repository.participant(organization, participant)
        return SdrDetail(member, await load_dashboard(reader, organization, filters))
