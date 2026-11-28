from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.identity.application.profile import UpdateProfile
from app.shared.errors import DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency


class AuthConfiguration(BaseModel):
    url: str
    publishable_key: str


class ProfileResponse(BaseModel):
    id: UUID
    display_name: str
    email: str
    platform_roles: list[str]


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    display_name: str = Field(min_length=1, max_length=100)


def build_identity_router(
    dependency: SessionDependency,
    url: str | None,
    public_key: str | None,
) -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["identity"])

    @router.get("/auth/config")
    async def auth_configuration() -> AuthConfiguration:
        if not url or not public_key:
            raise DependencyUnavailable("El acceso todavía no está configurado.")
        return AuthConfiguration(url=url, publishable_key=public_key)

    @router.get("/me")
    async def me(
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> ProfileResponse:
        return ProfileResponse(
            id=services.user.id,
            display_name=services.user.display_name,
            email=services.user.email,
            platform_roles=await services.platform.roles(services.user.id),
        )

    @router.patch("/me")
    async def update_profile(
        body: ProfileUpdate,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> ProfileResponse:
        user = await UpdateProfile(services.users).execute(services.user, body.display_name)
        return ProfileResponse(
            id=user.id,
            display_name=user.display_name,
            email=user.email,
            platform_roles=await services.platform.roles(user.id),
        )

    return router
