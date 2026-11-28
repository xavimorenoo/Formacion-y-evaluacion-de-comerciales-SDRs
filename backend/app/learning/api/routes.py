from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from app.evaluations.application.report import PostCallReports
from app.learning.application.service import LearningService
from app.learning.domain.models import (
    GreatMoment,
    LearningCapabilities,
    LearningFilters,
    MomentDraft,
    MomentPage,
    MomentStatus,
    ReplayDetail,
    ReplayPage,
    ReplaySummary,
)
from app.scenarios.domain.models import SpinLayer, utc_now
from app.shared.errors import DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency


class PublishReplay(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID
    simulation_id: UUID
    participant_membership_id: UUID | None = None
    title: str = Field(min_length=1, max_length=160)


class CreateMoment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID
    replay_id: UUID
    turn_id: UUID
    title: str = Field(min_length=1, max_length=160)
    explanation: str = Field(min_length=1, max_length=1000)
    spin: SpinLayer | None = None
    objection: str | None = Field(default=None, min_length=1, max_length=80)


class ModerateMoment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)
    status: MomentStatus


def _service(services: RequestServices) -> LearningService:
    if (
        services.learning is None
        or services.learning_source is None
        or services.evaluations is None
    ):
        raise DependencyUnavailable("La biblioteca todavía no está configurada.")
    return LearningService(
        services.learning,
        services.learning_source,
        PostCallReports(
            services.simulations, services.scenarios, services.evaluations, services.organizations
        ),
        services.scenarios,
        services.organizations,
    )


def build_learning_router(authenticated: SessionDependency) -> APIRouter:
    router = APIRouter(prefix="/v1/organizations/{organization_id}/learning", tags=["learning"])
    services_type = Annotated[RequestServices, Depends(authenticated, scope="function")]

    @router.get("/config")
    async def config(organization_id: UUID, services: services_type) -> LearningCapabilities:
        return await _service(services).capabilities(services.user.id, organization_id)

    @router.get("/replays")
    async def replays(
        organization_id: UUID,
        services: services_type,
        q: Annotated[str, Query(max_length=120)] = "",
        page: Annotated[int, Query(ge=1, le=10000)] = 1,
    ) -> ReplayPage:
        return await _service(services).replays(services.user.id, organization_id, q, page)

    @router.get("/replays/by-simulation/{simulation_id}")
    async def active(
        organization_id: UUID, simulation_id: UUID, services: services_type
    ) -> ReplaySummary | None:
        return await _service(services).active_for_call(
            services.user.id, organization_id, simulation_id
        )

    @router.post("/replays", status_code=201)
    async def publish(
        organization_id: UUID, data: PublishReplay, services: services_type
    ) -> ReplaySummary:
        return await _service(services).publish(
            services.user.id,
            organization_id,
            data.id,
            data.simulation_id,
            data.participant_membership_id,
            data.title,
            utc_now(),
        )

    @router.get("/replays/{replay_id}")
    async def detail(
        organization_id: UUID, replay_id: UUID, services: services_type
    ) -> ReplayDetail:
        return await _service(services).detail(services.user.id, organization_id, replay_id)

    @router.post("/replays/{replay_id}/revoke")
    async def revoke(
        organization_id: UUID, replay_id: UUID, services: services_type
    ) -> dict[str, bool]:
        await _service(services).revoke(services.user.id, organization_id, replay_id, utc_now())
        return {"revoked": True}

    @router.get("/moments")
    async def moments(
        organization_id: UUID,
        services: services_type,
        q: Annotated[str, Query(max_length=120)] = "",
        spin: SpinLayer | None = None,
        objection: Annotated[str | None, Query(max_length=80)] = None,
        industry: Annotated[str | None, Query(max_length=120)] = None,
        persona: Annotated[str | None, Query(max_length=160)] = None,
        product: Annotated[str | None, Query(max_length=500)] = None,
        status: MomentStatus = MomentStatus.PUBLISHED,
        page: Annotated[int, Query(ge=1, le=10000)] = 1,
    ) -> MomentPage:
        return await _service(services).moments(
            services.user.id,
            organization_id,
            LearningFilters(
                q.strip(),
                spin,
                objection,
                industry,
                persona,
                product,
                status,
                page,
            ),
        )

    @router.post("/moments", status_code=201)
    async def mark(
        organization_id: UUID, data: CreateMoment, services: services_type
    ) -> GreatMoment:
        return await _service(services).mark(
            services.user.id,
            organization_id,
            data.id,
            data.replay_id,
            data.turn_id,
            MomentDraft(data.title, data.explanation, data.spin, data.objection),
            utc_now(),
        )

    @router.patch("/moments/{moment_id}")
    async def moderate(
        organization_id: UUID, moment_id: UUID, data: ModerateMoment, services: services_type
    ) -> GreatMoment:
        return await _service(services).moderate(
            services.user.id,
            organization_id,
            moment_id,
            data.expected_revision,
            data.status,
            utc_now(),
        )

    return router
