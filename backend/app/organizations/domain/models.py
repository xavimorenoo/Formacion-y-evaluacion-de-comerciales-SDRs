from dataclasses import dataclass
from uuid import UUID

from app.organizations.domain.roles import Permission, Role


@dataclass(frozen=True)
class Organization:
    id: UUID
    name: str
    slug: str


@dataclass(frozen=True)
class Membership:
    id: UUID
    organization_id: UUID
    user_id: UUID
    display_name: str
    roles: frozenset[Role]
    active: bool


@dataclass(frozen=True)
class OrganizationContext:
    user_id: UUID
    organization_id: UUID
    permissions: frozenset[Permission]
