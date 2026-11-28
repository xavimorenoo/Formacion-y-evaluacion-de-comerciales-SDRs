from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.analytics.domain.models import (
    AssignedScenario,
    Attempt,
    DashboardFilter,
    ScenarioOption,
)
from app.organizations.domain.models import OrganizationContext


class ParticipantAnalytics(Protocol):
    async def set_context(self, context: OrganizationContext) -> None: ...
    async def attempts(
        self, organization_id: UUID, filters: DashboardFilter, limit: int, offset: int = 0
    ) -> tuple[Attempt, ...]: ...
    async def count(self, organization_id: UUID, filters: DashboardFilter) -> int: ...
    async def scenarios(self, organization_id: UUID) -> tuple[ScenarioOption, ...]: ...
    async def assignments(self, organization_id: UUID) -> tuple[AssignedScenario, ...]: ...


class DashboardClock(Protocol):
    def __call__(self) -> datetime: ...
