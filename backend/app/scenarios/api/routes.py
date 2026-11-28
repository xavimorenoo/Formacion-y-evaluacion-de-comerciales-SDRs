"""Authenticated scenario catalog and builder endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.scenarios.api.schemas import (
    PublishedVersionResponse,
    PublishRequest,
    ScenarioBuilderResponse,
    ScenarioCatalogResponse,
    ScenarioCreate,
    ScenarioDraftUpdate,
    ScenarioStateUpdate,
)
from app.scenarios.application.builder import ScenarioBuilder
from app.scenarios.domain.models import utc_now
from app.shared.http.session import RequestServices, SessionDependency


def build_scenario_router(dependency: SessionDependency) -> APIRouter:
    router = APIRouter(prefix="/v1/organizations/{organization_id}/scenarios", tags=["scenarios"])

    @router.get("")
    async def catalog(
        organization_id: UUID,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> ScenarioCatalogResponse:
        result = await ScenarioBuilder(services.scenarios, services.organizations).catalog(
            services.user.id, organization_id
        )
        return ScenarioCatalogResponse.from_result(result)

    @router.post("", status_code=201)
    async def create(
        organization_id: UUID,
        body: ScenarioCreate,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> ScenarioBuilderResponse:
        result = await ScenarioBuilder(services.scenarios, services.organizations).create(
            services.user.id,
            organization_id,
            body.title,
            body.description,
            utc_now(),
        )
        return ScenarioBuilderResponse.from_result(result)

    @router.get("/{scenario_id}")
    async def detail(
        organization_id: UUID,
        scenario_id: UUID,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> ScenarioBuilderResponse:
        result = await ScenarioBuilder(services.scenarios, services.organizations).detail(
            services.user.id, organization_id, scenario_id
        )
        return ScenarioBuilderResponse.from_result(result)

    @router.put("/{scenario_id}/draft")
    async def save(
        organization_id: UUID,
        scenario_id: UUID,
        body: ScenarioDraftUpdate,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> ScenarioBuilderResponse:
        result = await ScenarioBuilder(services.scenarios, services.organizations).save(
            services.user.id,
            organization_id,
            scenario_id,
            body.revision,
            body.to_changes(),
            utc_now(),
        )
        return ScenarioBuilderResponse.from_result(result)

    @router.post("/{scenario_id}/publish", status_code=201)
    async def publish(
        organization_id: UUID,
        scenario_id: UUID,
        body: PublishRequest,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> PublishedVersionResponse:
        version = await ScenarioBuilder(services.scenarios, services.organizations).publish(
            services.user.id,
            organization_id,
            scenario_id,
            body.revision,
            utc_now(),
            reviewed_generation=body.reviewed_generation,
        )
        return PublishedVersionResponse.from_domain(version)

    @router.patch("/{scenario_id}/state")
    async def state(
        organization_id: UUID,
        scenario_id: UUID,
        body: ScenarioStateUpdate,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> ScenarioBuilderResponse:
        builder = ScenarioBuilder(services.scenarios, services.organizations)
        await builder.set_archived(
            services.user.id,
            organization_id,
            scenario_id,
            body.archived,
            utc_now(),
        )
        result = await builder.detail(services.user.id, organization_id, scenario_id)
        return ScenarioBuilderResponse.from_result(result)

    return router
