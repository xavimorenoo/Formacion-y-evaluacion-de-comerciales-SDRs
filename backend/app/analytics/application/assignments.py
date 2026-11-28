from datetime import datetime, timedelta
from uuid import UUID

from app.analytics.application.ports import DashboardClock
from app.analytics.application.team_ports import AssignmentRepository
from app.analytics.domain.team import AssignmentView
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.roles import Permission, Role
from app.shared.errors import Conflict, InvalidInput, ResourceNotFound


class ManageAssignments:
    def __init__(
        self,
        repository: AssignmentRepository,
        organizations: OrganizationRepository,
        clock: DashboardClock,
    ) -> None:
        self._repository, self._organizations, self._clock = repository, organizations, clock
        self._access = OrganizationAccess(organizations)

    async def _authorize(self, actor: UUID, organization: UUID) -> None:
        await self._access.authorize(actor, organization, Permission.ASSIGNMENTS_MANAGE)
        # Member/role changes take the same organization lock. Recheck after waiting.
        await self._organizations.lock_organization(organization)
        context = await self._access.authorize(actor, organization, Permission.ASSIGNMENTS_MANAGE)
        await self._repository.set_context(context)

    async def create(
        self,
        actor: UUID,
        organization: UUID,
        participant: UUID,
        version: UUID,
        due: datetime | None,
    ) -> AssignmentView:
        await self._authorize(actor, organization)
        now = self._clock()
        if due is not None and (
            due.tzinfo is None or due <= now or due > now + timedelta(days=365)
        ):
            raise InvalidInput("El plazo debe ser futuro y de hasta 365 días.")
        member = await self._organizations.get_member(organization, participant)
        if member is None or not member.active or Role.SDR not in member.roles:
            raise ResourceNotFound("Selecciona un SDR activo de esta empresa.")
        view, created = await self._repository.create(
            organization, participant, version, actor, now, due
        )
        if not created and view.assignment.due_at != due:
            raise Conflict(
                "Esta versión ya está asignada con otro plazo. "
                "Cancela la asignación para cambiarlo."
            )
        if created:
            await self._organizations.audit(
                organization, actor, "assignment.created", view.assignment.id
            )
        return view

    async def cancel(self, actor: UUID, organization: UUID, assignment: UUID) -> AssignmentView:
        await self._authorize(actor, organization)
        view, changed = await self._repository.cancel(organization, assignment, self._clock())
        if changed:
            await self._organizations.audit(organization, actor, "assignment.cancelled", assignment)
        return view
