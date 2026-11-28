from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.observability.application.history import ReadAIHistory, RunPage, UsagePage
from app.shared.errors import AccessDenied, DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency


def build_observability_router(
    authenticated: SessionDependency,
    snapshot: Callable[[], dict[str, object]],
) -> APIRouter:
    router = APIRouter(tags=["observability"])
    services_type = Annotated[RequestServices, Depends(authenticated)]

    @router.get("/v1/organizations/{organization_id}/observability/ai-runs", response_model=RunPage)
    async def runs(
        organization_id: UUID,
        services: services_type,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    ) -> RunPage:
        finish = end or datetime.now(UTC)
        begin = start or finish - timedelta(days=7)
        return await _service(services).runs(
            services.user.id, organization_id, begin, finish, limit, offset
        )

    @router.get(
        "/v1/organizations/{organization_id}/observability/ai-usage", response_model=UsagePage
    )
    async def usage(
        organization_id: UUID,
        services: services_type,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> UsagePage:
        finish = end or datetime.now(UTC)
        begin = start or finish - timedelta(days=7)
        groups = await _service(services).usage(services.user.id, organization_id, begin, finish)
        return UsagePage(begin, finish, groups[:200], len(groups) > 200)

    @router.get("/v1/platform/observability")
    async def operational(services: services_type) -> dict[str, object]:
        if not await services.platform.can_support(services.user.id):
            raise AccessDenied("No tienes permiso para consultar la operación de la plataforma.")
        return snapshot()

    return router


def _service(services: RequestServices) -> ReadAIHistory:
    if services.ai_history is None:
        raise DependencyUnavailable("La telemetría no está configurada.")
    return ReadAIHistory(services.organizations, services.ai_history)
