from typing import Protocol
from uuid import UUID

from app.organizations.domain.models import OrganizationContext
from app.prospects.domain.models import ProspectPersona


class ProspectPersonaRepository(Protocol):
    async def set_context(self, context: OrganizationContext) -> None: ...
    async def add(self, persona: ProspectPersona) -> None: ...
    async def list(self, organization_id: UUID) -> list[ProspectPersona]: ...
