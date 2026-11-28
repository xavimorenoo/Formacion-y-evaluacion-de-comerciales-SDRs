"""Invitation lifecycle and one-attempt batteries; no SDK or SQL dependencies."""

import secrets
from datetime import datetime
from uuid import UUID, uuid4

from app.hiring.application.ports import HiringRepository
from app.hiring.domain.models import (
    Assessment,
    AssessmentSlot,
    AssessmentView,
    InvitationCreated,
    ResultsPolicy,
    invitation_hash,
    validate_invitation,
)
from app.identity.domain.models import User
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission, Role
from app.scenarios.application.ports import ScenarioRepository
from app.shared.errors import AccessDenied, Conflict, ResourceNotFound
from app.simulations.application.ports import SimulationRepository
from app.simulations.domain.engine import SimulationEngine


class HiringService:
    def __init__(
        self,
        hiring: HiringRepository,
        organizations: OrganizationRepository,
        scenarios: ScenarioRepository,
        simulations: SimulationRepository,
    ) -> None:
        self.hiring, self.organizations, self.scenarios, self.simulations = (
            hiring,
            organizations,
            scenarios,
            simulations,
        )
        self.access = OrganizationAccess(organizations)

    async def manager(self, actor: UUID, organization: UUID) -> OrganizationContext:
        context = await self.access.authorize(actor, organization, Permission.HIRING_MANAGE)
        await self.hiring.set_context(context)
        await self.scenarios.set_context(context)
        return context

    async def create(
        self,
        actor: UUID,
        organization: UUID,
        name: str,
        email: str,
        versions: tuple[UUID, ...],
        expires: datetime,
        policy: ResultsPolicy,
        now: datetime,
    ) -> InvitationCreated:
        name, email = validate_invitation(name, email, versions, expires, now)
        await self.manager(actor, organization)
        await self.organizations.lock_organization(organization)
        context = await self.manager(actor, organization)
        await self.scenarios.set_context(context)
        for version_id in versions:
            version = await self.scenarios.get_version(organization, version_id)
            if version:
                await self.scenarios.lock_scenario(organization, version.scenario_id)
            scenario = (
                await self.scenarios.get_scenario(organization, version.scenario_id)
                if version
                else None
            )
            if scenario is None or scenario.archived_at:
                raise ResourceNotFound("Selecciona versiones publicadas de escenarios activos.")
        token = secrets.token_urlsafe(32)
        assessment = Assessment(
            uuid4(), organization, name, email, invitation_hash(token), now, expires, policy
        )
        await self.hiring.create(
            assessment,
            tuple(
                AssessmentSlot(uuid4(), assessment.id, version, index + 1)
                for index, version in enumerate(versions)
            ),
        )
        await self.organizations.audit(organization, actor, "candidate.invited", assessment.id)
        return InvitationCreated(await self.required_view(organization, assessment.id), token)

    async def accept(self, user: User, token: str, now: datetime) -> AssessmentView:
        invitation = await self.hiring.invitation(invitation_hash(token))
        if invitation is None or invitation.email != user.email.strip().lower():
            raise ResourceNotFound("La invitación no está disponible para esta cuenta.")
        organization = invitation.organization_id
        if invitation.accepted_at:
            raise Conflict("Esta invitación ya se ha utilizado. Entra en Mis pruebas.")
        await self.organizations.lock_organization(organization)
        invitation = await self.hiring.get(organization, invitation.id, lock=True)
        if invitation is None:
            raise ResourceNotFound("La invitación no está disponible.")
        invitation.require_available(now)
        if invitation.accepted_at:
            raise Conflict("Esta invitación ya se ha utilizado. Entra en Mis pruebas.")
        existing = await self.organizations.own_membership(user.id, organization)
        if existing and (not existing.active or existing.roles != frozenset({Role.CANDIDATE})):
            raise AccessDenied("Esta cuenta pertenece al equipo o está desactivada en la empresa.")
        context = OrganizationContext(
            user.id, organization, frozenset({Permission.ORGANIZATION_READ})
        )
        await self.hiring.set_context(context)
        await self.hiring.claim(invitation, user.id, now)
        await self.organizations.set_context(context)
        await self.organizations.audit(
            organization, user.id, "candidate.invitation_accepted", invitation.id
        )
        return await self.required_view(organization, invitation.id)

    async def candidate(
        self,
        actor: UUID,
        organization: UUID,
        assessment: UUID,
        now: datetime,
        *,
        lock: bool = False,
    ) -> tuple[OrganizationContext, Assessment]:
        context = await self.access.authorize(actor, organization, Permission.ORGANIZATION_READ)
        member = await self.organizations.own_membership(actor, organization)
        if member is None or member.roles != frozenset({Role.CANDIDATE}):
            raise AccessDenied("Este acceso está reservado al candidato invitado.")
        await self.hiring.set_context(context)
        item = await self.hiring.get(organization, assessment, lock=lock)
        if item is None or item.participant_membership_id != member.id:
            raise ResourceNotFound("La prueba no está disponible.")
        item.require_available(now)
        return context, item

    async def required_view(self, organization: UUID, assessment: UUID) -> AssessmentView:
        item = await self.hiring.view(organization, assessment)
        if item is None:
            raise ResourceNotFound("La batería de pruebas no está disponible.")
        return item

    async def start(
        self,
        actor: UUID,
        organization: UUID,
        assessment: UUID,
        slot_id: UUID,
        hypothesis: str,
        now: datetime,
    ) -> UUID:
        await self.organizations.lock_organization(organization)
        context, item = await self.candidate(actor, organization, assessment, now)
        slot = await self.hiring.slot(organization, assessment, slot_id)
        if slot is None:
            raise ResourceNotFound("La asignación no está disponible.")
        if slot.simulation_id:
            return slot.simulation_id
        await self.hiring.scope(context, slot)
        locked = await self.hiring.slot(organization, assessment, slot_id, lock=True)
        if locked is None:
            raise ResourceNotFound("La asignación no está disponible.")
        await self.scenarios.set_context(context)
        version = await self.scenarios.get_version(organization, slot.scenario_version_id)
        scenario = (
            await self.scenarios.get_scenario(organization, version.scenario_id)
            if version
            else None
        )
        if version is None or scenario is None or scenario.archived_at:
            raise Conflict("El escenario asignado está archivado o no está disponible.")
        assert item.participant_membership_id is not None
        start = SimulationEngine().start(
            version, item.participant_membership_id, hypothesis, secrets.randbits(31), now
        )
        await self.hiring.scope(context, slot, start.simulation.id)
        await self.simulations.set_context(context)
        await self.simulations.add_start(start)
        await self.hiring.bind(organization, slot_id, start.simulation.id)
        await self.organizations.audit(
            organization, actor, "candidate.simulation_started", start.simulation.id
        )
        return start.simulation.id

    async def revoke(
        self, actor: UUID, organization: UUID, assessment: UUID, now: datetime
    ) -> AssessmentView:
        await self.manager(actor, organization)
        await self.organizations.lock_organization(organization)
        await self.manager(actor, organization)
        item = await self.hiring.get(organization, assessment, lock=True)
        if item is None:
            raise ResourceNotFound("La invitación no está disponible.")
        if item.revoked_at is None:
            await self.hiring.revoke(organization, assessment, now)
            await self.organizations.audit(
                organization, actor, "candidate.invitation_revoked", assessment
            )
        return await self.required_view(organization, assessment)

    async def authorize_simulation(
        self, actor: UUID, organization: UUID, simulation: UUID, now: datetime
    ) -> OrganizationContext:
        context = await self.access.authorize(actor, organization, Permission.ORGANIZATION_READ)
        await self.hiring.set_context(context)
        target = await self.hiring.for_simulation(organization, simulation)
        if target is None:
            raise ResourceNotFound("La llamada asignada no está disponible.")
        item, slot = target
        context, _ = await self.candidate(actor, organization, item.id, now)
        await self.hiring.scope(context, slot)
        return context
