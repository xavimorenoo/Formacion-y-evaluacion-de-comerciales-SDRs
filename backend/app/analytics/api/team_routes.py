from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.analytics.application.assignments import ManageAssignments
from app.analytics.application.team_dashboard import ReadTeamDashboard
from app.analytics.application.team_reports import ReadTeamReport
from app.analytics.domain.models import AssistanceFilter, DashboardFilter
from app.analytics.domain.team import AssignmentView, SdrDetail, TeamDashboard
from app.evaluations.application.report import PostCallReports
from app.evaluations.domain.report import PostCallReport
from app.scenarios.domain.models import utc_now
from app.shared.errors import DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency


class AssignmentInput(BaseModel):
    participant_membership_id: UUID
    scenario_version_id: UUID
    due_at: datetime | None = None


def build_team_analytics_router(authenticated: SessionDependency) -> APIRouter:
    router = APIRouter(
        prefix="/v1/organizations/{organization_id}/analytics/team", tags=["team analytics"]
    )
    services_type = Annotated[RequestServices, Depends(authenticated, scope="function")]

    @router.get("", response_model=TeamDashboard)
    async def dashboard(
        organization_id: UUID,
        services: services_type,
        since: datetime | None = None,
        until: datetime | None = None,
        scenario_id: UUID | None = None,
        assistance: AssistanceFilter = AssistanceFilter.ALL,
        page: Annotated[int, Query(ge=1, le=10000)] = 1,
        search: Annotated[str, Query(max_length=100)] = "",
        assignment_page: Annotated[int, Query(ge=1, le=10000)] = 1,
    ) -> TeamDashboard:
        return await _dashboard(services).get(
            services.user.id,
            organization_id,
            _filters(since, until, scenario_id, assistance, page),
            search,
            assignment_page,
        )

    @router.get("/{participant_id}", response_model=SdrDetail)
    async def detail(
        organization_id: UUID,
        participant_id: UUID,
        services: services_type,
        since: datetime | None = None,
        until: datetime | None = None,
        scenario_id: UUID | None = None,
        assistance: AssistanceFilter = AssistanceFilter.ALL,
        page: Annotated[int, Query(ge=1, le=10000)] = 1,
    ) -> SdrDetail:
        return await _dashboard(services).detail(
            services.user.id,
            organization_id,
            participant_id,
            _filters(since, until, scenario_id, assistance, page),
        )

    @router.post("/assignments", response_model=AssignmentView, status_code=201)
    async def assign(
        organization_id: UUID, data: AssignmentInput, services: services_type
    ) -> AssignmentView:
        return await _assignments(services).create(
            services.user.id,
            organization_id,
            data.participant_membership_id,
            data.scenario_version_id,
            data.due_at,
        )

    @router.patch("/assignments/{assignment_id}/cancel", response_model=AssignmentView)
    async def cancel(
        organization_id: UUID, assignment_id: UUID, services: services_type
    ) -> AssignmentView:
        return await _assignments(services).cancel(services.user.id, organization_id, assignment_id)

    @router.get("/{participant_id}/reports/{simulation_id}", response_model=PostCallReport)
    async def report(
        organization_id: UUID, participant_id: UUID, simulation_id: UUID, services: services_type
    ) -> PostCallReport:
        if services.team_reports is None or services.evaluations is None:
            raise DependencyUnavailable("El informe de equipo no está configurado.")
        return await ReadTeamReport(
            services.team_reports,
            PostCallReports(
                services.simulations,
                services.scenarios,
                services.evaluations,
                services.organizations,
            ),
            services.organizations,
        ).get(services.user.id, organization_id, participant_id, simulation_id)

    return router


def _filters(
    since: datetime | None,
    until: datetime | None,
    scenario: UUID | None,
    assistance: AssistanceFilter,
    page: int,
) -> DashboardFilter:
    now = utc_now()
    return DashboardFilter(
        since or now - timedelta(days=90), until or now, scenario, assistance, page
    )


def _dashboard(services: RequestServices) -> ReadTeamDashboard:
    if services.team_analytics is None:
        raise DependencyUnavailable("La analítica de equipo no está configurada.")
    return ReadTeamDashboard(services.team_analytics, services.organizations, utc_now)


def _assignments(services: RequestServices) -> ManageAssignments:
    if services.assignments is None:
        raise DependencyUnavailable("Las asignaciones no están configuradas.")
    return ManageAssignments(services.assignments, services.organizations, utc_now)
