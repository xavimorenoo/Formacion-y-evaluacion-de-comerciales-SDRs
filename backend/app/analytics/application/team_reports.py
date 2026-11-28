from uuid import UUID

from app.analytics.application.team_ports import TeamReportReader
from app.evaluations.application.report import PostCallReports
from app.evaluations.domain.report import PostCallReport
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission, Role
from app.shared.errors import ResourceNotFound


class ReadTeamReport:
    def __init__(
        self,
        reader: TeamReportReader,
        reports: PostCallReports,
        organizations: OrganizationRepository,
    ) -> None:
        self._reader, self._reports, self._organizations = reader, reports, organizations
        self._access = OrganizationAccess(organizations)

    async def get(
        self, actor: UUID, organization: UUID, participant: UUID, simulation: UUID
    ) -> PostCallReport:
        context = await self._access.authorize(actor, organization, Permission.ANALYTICS_READ_TEAM)
        member = await self._organizations.get_member(organization, participant)
        if member is None or not member.active or Role.SDR not in member.roles:
            raise ResourceNotFound("El SDR no está disponible.")
        await self._reader.set_context(context, participant)
        replay = await self._reader.replay(organization, simulation)
        if replay is None or replay.simulation.participant_membership_id != participant:
            raise ResourceNotFound("El informe no está disponible para este SDR.")
        return await self._reports.project(context, replay)
