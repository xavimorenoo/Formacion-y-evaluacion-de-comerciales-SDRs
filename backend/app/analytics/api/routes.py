from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.analytics.application.dashboard import ReadSdrDashboard
from app.analytics.domain.models import AssistanceFilter, DashboardFilter, SdrDashboard
from app.scenarios.domain.models import utc_now
from app.shared.errors import DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency


def build_analytics_router(authenticated: SessionDependency) -> APIRouter:
    router = APIRouter(prefix="/v1/organizations/{organization_id}/analytics", tags=["analytics"])

    @router.get("/me", response_model=SdrDashboard)
    async def own_dashboard(
        organization_id: UUID,
        services: Annotated[RequestServices, Depends(authenticated, scope="function")],
        since: datetime | None = None,
        until: datetime | None = None,
        scenario_id: UUID | None = None,
        assistance: AssistanceFilter = AssistanceFilter.ALL,
        page: Annotated[int, Query(ge=1, le=10000)] = 1,
    ) -> SdrDashboard:
        if services.analytics is None:
            raise DependencyUnavailable("La analítica todavía no está configurada.")
        now = utc_now()
        return await ReadSdrDashboard(services.analytics, services.organizations, utc_now).get(
            services.user.id,
            organization_id,
            DashboardFilter(
                since or now - timedelta(days=90), until or now, scenario_id, assistance, page
            ),
        )

    return router
