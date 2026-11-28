from datetime import timedelta
from uuid import UUID

from app.analytics.application.ports import DashboardClock, ParticipantAnalytics
from app.analytics.domain.models import PAGE_SIZE, SAMPLE_LIMIT, DashboardFilter, SdrDashboard
from app.analytics.domain.progress import history_item, performance
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission
from app.shared.errors import InvalidInput


class ReadSdrDashboard:
    def __init__(
        self,
        repository: ParticipantAnalytics,
        organizations: OrganizationRepository,
        clock: DashboardClock,
    ) -> None:
        self._repository = repository
        self._access = OrganizationAccess(organizations)
        self._clock = clock

    async def get(self, actor: UUID, organization: UUID, filters: DashboardFilter) -> SdrDashboard:
        validate_filters(filters, self._clock)
        context = await self._access.authorize(actor, organization, Permission.SIMULATION_READ_OWN)
        await self._repository.set_context(context)
        return await load_dashboard(self._repository, organization, filters)


def validate_filters(filters: DashboardFilter, clock: DashboardClock) -> None:
    if (
        filters.since.tzinfo is None
        or filters.until.tzinfo is None
        or filters.since >= filters.until
        or filters.until - filters.since > timedelta(days=366)
        or not 1 <= filters.page <= 10000
        or filters.until > clock() + timedelta(days=1)
    ):
        raise InvalidInput("Selecciona un intervalo válido de hasta 366 días.")


async def load_dashboard(
    repository: ParticipantAnalytics, organization: UUID, filters: DashboardFilter
) -> SdrDashboard:
    # One transaction/session: keep queries sequential; never load turn history.
    total = await repository.count(organization, filters)
    sample = await repository.attempts(organization, filters, SAMPLE_LIMIT)
    offset = (filters.page - 1) * PAGE_SIZE
    page = (
        sample[offset : offset + PAGE_SIZE]
        if offset + PAGE_SIZE <= len(sample)
        else (await repository.attempts(organization, filters, PAGE_SIZE, offset))
    )
    return SdrDashboard(
        filters.since,
        filters.until,
        total,
        len(sample),
        SAMPLE_LIMIT,
        total > SAMPLE_LIMIT,
        filters.page,
        PAGE_SIZE,
        tuple(history_item(item) for item in page),
        performance(sample),
        await repository.scenarios(organization),
        await repository.assignments(organization),
    )
