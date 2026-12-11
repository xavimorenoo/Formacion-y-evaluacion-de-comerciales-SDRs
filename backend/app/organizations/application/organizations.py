import re
from uuid import UUID

from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.authorization import AuthorizationPolicy
from app.organizations.domain.models import Membership, Organization, OrganizationContext
from app.organizations.domain.roles import Permission
from app.shared.errors import InvalidInput, ResourceNotFound


class OrganizationAccess:
    def __init__(self, repository: OrganizationRepository) -> None:
        self._repository = repository
        self._policy = AuthorizationPolicy()

    async def authorize(
        self, user_id: UUID, organization_id: UUID, permission: Permission
    ) -> OrganizationContext:
        context, _ = await self.authorize_member(user_id, organization_id, permission)
        return context

    async def authorize_member(
        self, user_id: UUID, organization_id: UUID, permission: Permission
    ) -> tuple[OrganizationContext, Membership]:
        member = await self._repository.own_membership(user_id, organization_id)
        if member is None or not member.active:
            raise ResourceNotFound("La organización no está disponible.")
        context = self._policy.context(member)
        self._policy.require(context, permission)
        await self._repository.set_context(context)
        return context, member


class CreateOrganization:
    def __init__(self, repository: OrganizationRepository) -> None:
        self._repository = repository

    async def execute(self, user_id: UUID, name: str, slug: str) -> Organization:
        name = name.strip()
        if (
            not 1 <= len(name) <= 100
            or re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) is None
            or len(slug) > 80
        ):
            raise InvalidInput("Indica un nombre y un identificador válido para la organización.")
        organization = await self._repository.create(user_id, name, slug)
        await self._repository.audit(
            organization.id, user_id, "organization.created", organization.id
        )
        return organization


class RenameOrganization:
    def __init__(self, repository: OrganizationRepository) -> None:
        self._repository = repository

    async def execute(self, actor: UUID, organization_id: UUID, name: str) -> Organization:
        name = name.strip()
        if not 1 <= len(name) <= 100:
            raise InvalidInput("El nombre debe tener entre 1 y 100 caracteres.")
        access = OrganizationAccess(self._repository)
        await access.authorize(actor, organization_id, Permission.ORGANIZATION_UPDATE)
        await self._repository.lock_organization(organization_id)
        await access.authorize(actor, organization_id, Permission.ORGANIZATION_UPDATE)
        result = await self._repository.rename(organization_id, name)
        await self._repository.audit(
            organization_id, actor, "organization.renamed", organization_id
        )
        return result
