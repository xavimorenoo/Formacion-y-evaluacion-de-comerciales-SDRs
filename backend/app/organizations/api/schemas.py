from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.organizations.domain.roles import Permission, Role


class OrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class OrganizationRename(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    slug: str


class OrganizationDetail(OrganizationResponse):
    permissions: list[Permission]


class MemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    user_id: UUID
    display_name: str
    roles: frozenset[Role]
    active: bool


class MemberCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    roles: frozenset[Role] = Field(min_length=1, max_length=5)


class MemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roles: frozenset[Role] = Field(min_length=1, max_length=5)
    active: bool
