from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from app.analytics.domain.team import PeerComparison
from app.evaluations.application.report import PostCallReports
from app.evaluations.domain.report import PostCallReport
from app.hiring.application.reports import HiringReports
from app.hiring.application.service import HiringService
from app.hiring.domain.models import AssessmentView, InvitationCreated, ResultsPolicy
from app.organizations.domain.models import OrganizationContext
from app.scenarios.domain.models import utc_now
from app.shared.errors import DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency


class InvitationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    scenario_version_ids: tuple[UUID, ...] = Field(min_length=2, max_length=3)
    expires_at: datetime
    results_policy: ResultsPolicy = ResultsPolicy.WITHHELD


class AcceptInvitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=40, max_length=100)


class StartCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pain_hypothesis: str = Field(min_length=1, max_length=2000)


class CandidateStarted(BaseModel):
    simulation_id: UUID


class EvaluationsRequested(BaseModel):
    requested: int


def service(services: RequestServices) -> HiringService:
    if services.hiring is None:
        raise DependencyUnavailable("Selección no está configurada.")
    return HiringService(
        services.hiring, services.organizations, services.scenarios, services.simulations
    )


def reports(services: RequestServices) -> HiringReports:
    if services.evaluations is None:
        raise DependencyUnavailable("Las evaluaciones no están configuradas.")
    return HiringReports(
        service(services),
        PostCallReports(
            services.simulations, services.scenarios, services.evaluations, services.organizations
        ),
        services.evaluations,
    )


def build_hiring_router(authenticated: SessionDependency) -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["hiring"])
    dependencies = Annotated[RequestServices, Depends(authenticated, scope="function")]

    @router.post(
        "/organizations/{organization_id}/hiring", response_model=InvitationCreated, status_code=201
    )
    async def invite(
        organization_id: UUID, body: InvitationInput, services: dependencies
    ) -> InvitationCreated:
        return await service(services).create(
            services.user.id,
            organization_id,
            body.candidate_name,
            body.email,
            body.scenario_version_ids,
            body.expires_at,
            body.results_policy,
            utc_now(),
        )

    @router.get(
        "/organizations/{organization_id}/hiring", response_model=tuple[AssessmentView, ...]
    )
    async def roster(
        organization_id: UUID,
        services: dependencies,
        page: Annotated[int, Query(ge=1, le=10000)] = 1,
    ) -> tuple[AssessmentView, ...]:
        hiring = service(services)
        await hiring.manager(services.user.id, organization_id)
        return await hiring.hiring.list_views(organization_id, page)

    @router.post("/hiring/accept", response_model=AssessmentView)
    async def accept(body: AcceptInvitation, services: dependencies) -> AssessmentView:
        return await service(services).accept(services.user, body.token, utc_now())

    @router.get("/hiring/me", response_model=tuple[AssessmentView, ...])
    async def own(
        services: dependencies, page: Annotated[int, Query(ge=1, le=10000)] = 1
    ) -> tuple[AssessmentView, ...]:
        hiring = service(services)
        await hiring.hiring.set_context(
            OrganizationContext(services.user.id, UUID(int=0), frozenset())
        )
        return await hiring.hiring.list_views(None, page)

    @router.post(
        "/organizations/{organization_id}/hiring/{assessment_id}/slots/{slot_id}/start",
        response_model=CandidateStarted,
        status_code=201,
    )
    async def start(
        organization_id: UUID,
        assessment_id: UUID,
        slot_id: UUID,
        body: StartCandidate,
        services: dependencies,
    ) -> CandidateStarted:
        return CandidateStarted(
            simulation_id=await service(services).start(
                services.user.id,
                organization_id,
                assessment_id,
                slot_id,
                body.pain_hypothesis.strip(),
                utc_now(),
            )
        )

    @router.patch(
        "/organizations/{organization_id}/hiring/{assessment_id}/revoke",
        response_model=AssessmentView,
    )
    async def revoke(
        organization_id: UUID, assessment_id: UUID, services: dependencies
    ) -> AssessmentView:
        return await service(services).revoke(
            services.user.id, organization_id, assessment_id, utc_now()
        )

    @router.post(
        "/organizations/{organization_id}/hiring/{assessment_id}/evaluate",
        response_model=EvaluationsRequested,
        status_code=202,
    )
    async def evaluate(
        organization_id: UUID, assessment_id: UUID, services: dependencies
    ) -> EvaluationsRequested:
        return EvaluationsRequested(
            requested=await reports(services).evaluate(
                services.user.id, organization_id, assessment_id, utc_now()
            )
        )

    @router.get(
        "/organizations/{organization_id}/hiring/{assessment_id}/reports/{simulation_id}",
        response_model=PostCallReport,
    )
    async def manager_report(
        organization_id: UUID, assessment_id: UUID, simulation_id: UUID, services: dependencies
    ) -> PostCallReport:
        return await reports(services).get(
            services.user.id, organization_id, assessment_id, simulation_id, utc_now()
        )

    @router.get(
        "/organizations/{organization_id}/hiring/{assessment_id}/candidate-reports/{simulation_id}",
        response_model=PostCallReport,
    )
    async def candidate_report(
        organization_id: UUID, assessment_id: UUID, simulation_id: UUID, services: dependencies
    ) -> PostCallReport:
        return await reports(services).get(
            services.user.id,
            organization_id,
            assessment_id,
            simulation_id,
            utc_now(),
            candidate=True,
        )

    @router.get(
        "/organizations/{organization_id}/hiring/comparison",
        response_model=tuple[PeerComparison, ...],
    )
    async def compare(
        organization_id: UUID,
        services: dependencies,
        assessment: Annotated[list[UUID], Query(min_length=2, max_length=20)],
    ) -> tuple[PeerComparison, ...]:
        return await reports(services).compare(services.user.id, organization_id, tuple(assessment))

    return router
