from uuid import UUID

from app.identity.application.platform import PlatformAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import Organization, OrganizationContext
from app.organizations.domain.roles import Permission
from app.shared.errors import AccessDenied


class SupportOrganization:
    """Explicit, audited read of organization metadata; no implicit membership or write grant."""

    def __init__(self, platform: PlatformAccess, organizations: OrganizationRepository) -> None:
        self._platform = platform
        self._organizations = organizations

    async def execute(self, actor: UUID, organization_id: UUID) -> Organization:
        if not await self._platform.can_support(actor):
            raise AccessDenied("No tienes permiso de soporte de plataforma.")
        await self._organizations.set_context(
            OrganizationContext(
                actor,
                organization_id,
                frozenset({Permission.ORGANIZATION_READ}),
            )
        )
        organization = await self._organizations.get(organization_id)
        await self._organizations.audit(organization_id, actor, "platform.support", organization_id)
        return organization
