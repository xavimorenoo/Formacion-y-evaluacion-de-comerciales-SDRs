from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission
from app.shared.errors import InvalidInput
from app.shared.telemetry.ai import AIEvent


@dataclass(frozen=True)
class RunPage:
    total: int
    items: tuple[AIEvent, ...]


@dataclass(frozen=True)
class UsageGroup:
    operation: str
    provider: str
    model: str
    status: str
    currency: str | None
    runs: int
    mean_latency_ms: float
    input_tokens: int | None
    output_tokens: int | None
    cost: float | None
    known_input_runs: int
    known_output_runs: int
    known_cost_runs: int


@dataclass(frozen=True)
class UsagePage:
    start: datetime
    end: datetime
    groups: tuple[UsageGroup, ...]
    truncated: bool


class AIHistory(Protocol):
    async def runs(
        self, organization: UUID, start: datetime, end: datetime, limit: int, offset: int
    ) -> RunPage: ...
    async def usage(
        self, organization: UUID, start: datetime, end: datetime
    ) -> tuple[UsageGroup, ...]: ...


class ReadAIHistory:
    def __init__(self, organizations: OrganizationRepository, history: AIHistory) -> None:
        self._access, self._history = OrganizationAccess(organizations), history

    async def authorize(
        self, actor: UUID, organization: UUID, start: datetime, end: datetime
    ) -> None:
        if (
            start.tzinfo is None
            or end.tzinfo is None
            or not 0 < (end - start).total_seconds() <= 31 * 86400
        ):
            raise InvalidInput("Usa fechas con zona horaria y un intervalo máximo de 31 días.")
        await self._access.authorize(actor, organization, Permission.AUDIT_READ)

    async def runs(
        self,
        actor: UUID,
        organization: UUID,
        start: datetime,
        end: datetime,
        limit: int,
        offset: int,
    ) -> RunPage:
        await self.authorize(actor, organization, start, end)
        return await self._history.runs(organization, start, end, limit, offset)

    async def usage(
        self, actor: UUID, organization: UUID, start: datetime, end: datetime
    ) -> tuple[UsageGroup, ...]:
        await self.authorize(actor, organization, start, end)
        return await self._history.usage(organization, start, end)
