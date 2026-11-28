from dataclasses import replace
from typing import Protocol
from uuid import UUID

from app.analytics.domain.benchmarks import (
    BENCHMARK_LIMIT,
    BENCHMARK_PAGE_SIZE,
    BenchmarkEntry,
    BenchmarkScenario,
    BenchmarkVersion,
    benchmark_attempt,
    progression,
)
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.shared.errors import InvalidInput, ResourceNotFound


class BenchmarkReader(Protocol):
    async def set_context(self, context: OrganizationContext) -> None: ...
    async def versions(self, organization: UUID) -> tuple[BenchmarkVersion, ...]: ...
    async def version(self, organization: UUID, version: UUID) -> BenchmarkVersion | None: ...
    async def count(self, organization: UUID, version: UUID) -> int: ...
    async def entries(
        self, organization: UUID, version: UUID, limit: int, offset: int = 0
    ) -> tuple[BenchmarkEntry, ...]: ...


class ReadBenchmarks:
    def __init__(self, repository: BenchmarkReader, organizations: OrganizationRepository) -> None:
        self._repo, self._access = repository, OrganizationAccess(organizations)

    async def _authorize(self, actor: UUID, organization: UUID) -> None:
        context = await self._access.authorize(actor, organization, Permission.SIMULATION_READ_OWN)
        await self._repo.set_context(context)

    async def versions(self, actor: UUID, organization: UUID) -> tuple[BenchmarkVersion, ...]:
        await self._authorize(actor, organization)
        return await self._repo.versions(organization)

    async def get(
        self, actor: UUID, organization: UUID, version: UUID, page: int
    ) -> BenchmarkScenario:
        if not 1 <= page <= 10000:
            raise InvalidInput("Selecciona una página válida.")
        await self._authorize(actor, organization)
        selected = await self._repo.version(organization, version)
        if selected is None:
            raise ResourceNotFound("La versión de benchmark no está disponible.")
        total = await self._repo.count(organization, version)
        selected = replace(selected, total_attempts=total)
        sample = await self._repo.entries(organization, version, BENCHMARK_LIMIT)
        offset = (page - 1) * BENCHMARK_PAGE_SIZE
        history = (
            sample[offset : offset + BENCHMARK_PAGE_SIZE]
            if offset < BENCHMARK_LIMIT
            else (await self._repo.entries(organization, version, BENCHMARK_PAGE_SIZE, offset))
        )
        return BenchmarkScenario(
            selected,
            total,
            BENCHMARK_LIMIT,
            total > BENCHMARK_LIMIT,
            page,
            BENCHMARK_PAGE_SIZE,
            tuple(benchmark_attempt(entry, total - offset - i) for i, entry in enumerate(history)),
            progression(sample),
        )
