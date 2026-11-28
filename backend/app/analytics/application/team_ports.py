from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.analytics.application.ports import ParticipantAnalytics
from app.analytics.domain.models import DashboardFilter
from app.analytics.domain.team import (
    AssignmentVersion,
    AssignmentView,
    MemberSummary,
    TeamAttempt,
    TeamMember,
)
from app.organizations.domain.models import OrganizationContext
from app.simulations.domain.models import SimulationReplay


class TeamAnalytics(Protocol):
    async def set_context(self, context: OrganizationContext) -> None: ...
    async def member(self, organization: UUID, participant: UUID) -> TeamMember | None: ...
    async def member_count(self, organization: UUID, search: str) -> int: ...
    async def members(
        self, organization: UUID, filters: DashboardFilter, search: str
    ) -> tuple[MemberSummary, ...]: ...
    async def count(self, organization: UUID, filters: DashboardFilter, search: str) -> int: ...
    async def attempts(
        self, organization: UUID, filters: DashboardFilter, search: str
    ) -> tuple[TeamAttempt, ...]: ...
    async def participant(self, organization: UUID, participant: UUID) -> ParticipantAnalytics: ...
    async def assignments(
        self, organization: UUID, search: str, page: int
    ) -> tuple[AssignmentView, ...]: ...
    async def assignment_count(self, organization: UUID, search: str) -> int: ...
    async def versions(self, organization: UUID) -> tuple[AssignmentVersion, ...]: ...


class AssignmentRepository(Protocol):
    async def set_context(self, context: OrganizationContext) -> None: ...
    async def create(
        self,
        organization: UUID,
        participant: UUID,
        version: UUID,
        actor: UUID,
        now: datetime,
        due: datetime | None,
    ) -> tuple[AssignmentView, bool]: ...
    async def cancel(
        self, organization: UUID, assignment: UUID, now: datetime
    ) -> tuple[AssignmentView, bool]: ...


class TeamReportReader(Protocol):
    async def set_context(self, context: OrganizationContext, participant: UUID) -> None: ...
    async def replay(self, organization: UUID, simulation: UUID) -> SimulationReplay | None: ...
