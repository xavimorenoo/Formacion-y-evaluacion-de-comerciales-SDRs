from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.organizations.api.schemas import (
    MemberCreate,
    MemberResponse,
    MemberUpdate,
    OrganizationCreate,
    OrganizationDetail,
    OrganizationRename,
    OrganizationResponse,
)
from app.organizations.application.members import ManageMembers
from app.organizations.application.organizations import CreateOrganization, OrganizationAccess
from app.organizations.application.support import SupportOrganization
from app.organizations.domain.roles import Permission
from app.shared.http.session import RequestServices, SessionDependency


def build_organization_router(dependency: SessionDependency) -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["organizations"])

    @router.get("/organizations")
    async def organizations(
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> list[OrganizationResponse]:
        return [
            OrganizationResponse.model_validate(item)
            for item in await services.organizations.list_own(services.user.id)
        ]

    @router.post("/organizations", status_code=201)
    async def create(
        body: OrganizationCreate,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> OrganizationResponse:
        result = await CreateOrganization(services.organizations).execute(
            services.user.id,
            body.name,
            body.slug,
        )
        return OrganizationResponse.model_validate(result)

    @router.get("/organizations/{organization_id}")
    async def detail(
        organization_id: UUID,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> OrganizationDetail:
        context = await OrganizationAccess(services.organizations).authorize(
            services.user.id,
            organization_id,
            Permission.ORGANIZATION_READ,
        )
        result = await services.organizations.get(organization_id)
        return OrganizationDetail(
            id=result.id,
            name=result.name,
            slug=result.slug,
            permissions=sorted(context.permissions),
        )

    @router.patch("/organizations/{organization_id}")
    async def rename(
        organization_id: UUID,
        body: OrganizationRename,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> OrganizationResponse:
        access = OrganizationAccess(services.organizations)
        await access.authorize(services.user.id, organization_id, Permission.ORGANIZATION_UPDATE)
        await services.organizations.lock_organization(organization_id)
        await access.authorize(services.user.id, organization_id, Permission.ORGANIZATION_UPDATE)
        result = await services.organizations.rename(organization_id, body.name)
        await services.organizations.audit(
            organization_id, services.user.id, "organization.renamed", organization_id
        )
        return OrganizationResponse.model_validate(result)

    @router.get("/organizations/{organization_id}/members")
    async def members(
        organization_id: UUID,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> list[MemberResponse]:
        await OrganizationAccess(services.organizations).authorize(
            services.user.id,
            organization_id,
            Permission.MEMBERS_READ,
        )
        return [
            MemberResponse.model_validate(item)
            for item in await services.organizations.list_members(organization_id)
        ]

    @router.post("/organizations/{organization_id}/members", status_code=201)
    async def add_member(
        organization_id: UUID,
        body: MemberCreate,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> MemberResponse:
        result = await ManageMembers(services.organizations).add(
            services.user.id,
            organization_id,
            body.user_id,
            body.roles,
        )
        return MemberResponse.model_validate(result)

    @router.patch("/organizations/{organization_id}/members/{member_id}")
    async def update_member(
        organization_id: UUID,
        member_id: UUID,
        body: MemberUpdate,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> MemberResponse:
        result = await ManageMembers(services.organizations).change(
            services.user.id,
            organization_id,
            member_id,
            body.roles,
            body.active,
        )
        return MemberResponse.model_validate(result)

    @router.post("/support/organizations/{organization_id}")
    async def support(
        organization_id: UUID,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> OrganizationResponse:
        result = await SupportOrganization(services.platform, services.organizations).execute(
            services.user.id,
            organization_id,
        )
        return OrganizationResponse.model_validate(result)

    return router
