from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.analytics.application.benchmarks import ReadBenchmarks
from app.analytics.domain.benchmarks import BenchmarkScenario, BenchmarkVersion
from app.shared.errors import DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency


def build_benchmark_router(authenticated: SessionDependency) -> APIRouter:
    router = APIRouter(prefix="/v1/organizations/{organization_id}/benchmarks", tags=["benchmarks"])
    services_type = Annotated[RequestServices, Depends(authenticated, scope="function")]

    def reader(services: RequestServices) -> ReadBenchmarks:
        if services.benchmarks is None:
            raise DependencyUnavailable("Los benchmarks todavía no están configurados.")
        return ReadBenchmarks(services.benchmarks, services.organizations)

    @router.get("")
    async def versions(
        organization_id: UUID, services: services_type
    ) -> tuple[BenchmarkVersion, ...]:
        return await reader(services).versions(services.user.id, organization_id)

    @router.get("/{version_id}")
    async def detail(
        organization_id: UUID,
        version_id: UUID,
        services: services_type,
        page: Annotated[int, Query(ge=1, le=10000)] = 1,
    ) -> BenchmarkScenario:
        return await reader(services).get(services.user.id, organization_id, version_id, page)

    return router
