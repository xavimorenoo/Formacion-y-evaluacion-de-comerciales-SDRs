from uuid import UUID

from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import Membership
from app.organizations.domain.roles import Permission, Role, validate_roles
from app.shared.errors import Conflict, ResourceNotFound


class ManageMembers:
    def __init__(self, repository: OrganizationRepository) -> None:
        self._repository = repository
        self._access = OrganizationAccess(repository)

    async def change(
        self, actor: UUID, organization: UUID, member_id: UUID, roles: frozenset[Role], active: bool
    ) -> Membership:
        validate_roles(roles)
        await self._access.authorize(actor, organization, Permission.MEMBERS_MANAGE)
        # Serializes removals/demotions so concurrent admins cannot remove the last admin.
        await self._repository.lock_organization(organization)
        await self._access.authorize(actor, organization, Permission.MEMBERS_MANAGE)
        member = await self._repository.get_member(organization, member_id)
        if member is None:
            raise ResourceNotFound("La membresía no está disponible.")
        removing_admin = (
            member.active
            and Role.ORGANIZATION_ADMIN in member.roles
            and (not active or Role.ORGANIZATION_ADMIN not in roles)
        )
        if removing_admin and await self._repository.admin_count(organization) <= 1:
            raise Conflict("La organización debe conservar al menos un administrador activo.")
        result = await self._repository.change_member(organization, member_id, roles, active)
        await self._repository.audit(organization, actor, "membership.changed", member_id)
        return result

    async def add(
        self, actor: UUID, organization: UUID, user_id: UUID, roles: frozenset[Role]
    ) -> Membership:
        validate_roles(roles)
        await self._access.authorize(actor, organization, Permission.MEMBERS_MANAGE)
        await self._repository.lock_organization(organization)
        await self._access.authorize(actor, organization, Permission.MEMBERS_MANAGE)
        result = await self._repository.add_member(organization, user_id, roles)
        await self._repository.audit(organization, actor, "membership.created", result.id)
        return result
