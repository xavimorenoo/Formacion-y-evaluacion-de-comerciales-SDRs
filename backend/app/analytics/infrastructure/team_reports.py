from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.shared.errors import AccessDenied
from app.shared.persistence.context import set_context
from app.simulations.domain.models import SimulationReplay
from app.simulations.infrastructure.repository import SqlSimulations


class SqlTeamReportReader:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._simulations = SqlSimulations(session)

    async def set_context(self, context: OrganizationContext, participant: UUID) -> None:
        if Permission.ANALYTICS_READ_TEAM not in context.permissions:
            raise AccessDenied("No puedes consultar informes del equipo.")
        await self._simulations.set_context(context)
        await set_context(
            self._session, can_read_team_reports="true", team_report_participant_id=str(participant)
        )

    async def replay(self, organization: UUID, simulation: UUID) -> SimulationReplay | None:
        return await self._simulations.replay(organization, simulation)
