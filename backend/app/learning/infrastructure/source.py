from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.infrastructure.team_reports import SqlTeamReportReader
from app.organizations.domain.models import OrganizationContext
from app.simulations.domain.models import SimulationReplay
from app.simulations.infrastructure.repository import SqlSimulations


class SqlLearningSource:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def load(
        self, context: OrganizationContext, participant: UUID, own: bool, simulation: UUID
    ) -> SimulationReplay | None:
        if own:
            reader = SqlSimulations(self._session)
            await reader.set_context(context)
            return await reader.replay(context.organization_id, simulation)
        team = SqlTeamReportReader(self._session)
        await team.set_context(context, participant)
        return await team.replay(context.organization_id, simulation)
