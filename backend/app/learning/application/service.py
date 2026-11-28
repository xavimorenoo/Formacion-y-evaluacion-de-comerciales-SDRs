"""Explicit publishing and editorial confirmation; no provider calls or live call writes."""

from dataclasses import replace
from datetime import datetime
from uuid import UUID

from app.evaluations.application.report import PostCallReports
from app.learning.application.ports import LearningRepository, LearningSource
from app.learning.domain.models import (
    GreatMoment,
    LearningCapabilities,
    LearningFilters,
    MomentDraft,
    MomentPage,
    MomentStatus,
    ReplayDetail,
    ReplayPage,
    ReplaySummary,
    SharedReplay,
    TurnReference,
    text,
)
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission, Role
from app.scenarios.application.ports import ScenarioRepository
from app.shared.errors import Conflict, ResourceNotFound
from app.simulations.domain.lineage import effective_replay
from app.simulations.domain.models import EventType, Speaker


class LearningService:
    def __init__(
        self,
        repository: LearningRepository,
        source: LearningSource,
        reports: PostCallReports,
        scenarios: ScenarioRepository,
        organizations: OrganizationRepository,
    ) -> None:
        self._repo, self._source, self._reports = repository, source, reports
        self._scenarios, self._organizations = scenarios, organizations
        self._access = OrganizationAccess(organizations)

    async def _authorize(
        self, actor: UUID, organization: UUID, permission: Permission, *, write: bool = False
    ) -> OrganizationContext:
        context = await self._access.authorize(actor, organization, permission)
        if write:
            await self._organizations.lock_organization(organization)
            context = await self._access.authorize(actor, organization, permission)
        return context

    async def capabilities(self, actor: UUID, organization: UUID) -> LearningCapabilities:
        context = await self._authorize(actor, organization, Permission.REPLAY_READ)
        return LearningCapabilities(
            Permission.REPLAY_PUBLISH in context.permissions,
            Permission.MOMENT_PROPOSE in context.permissions,
            await self._repo.options(organization),
        )

    async def replays(self, actor: UUID, organization: UUID, search: str, page: int) -> ReplayPage:
        await self._authorize(actor, organization, Permission.REPLAY_READ)
        LearningFilters(search=search, page=page)
        return await self._repo.replays(organization, search.strip(), page)

    async def moments(
        self, actor: UUID, organization: UUID, filters: LearningFilters
    ) -> MomentPage:
        await self._authorize(actor, organization, Permission.REPLAY_READ)
        return await self._repo.moments(organization, filters)

    async def detail(self, actor: UUID, organization: UUID, replay: UUID) -> ReplayDetail:
        context = await self._authorize(actor, organization, Permission.REPLAY_READ)
        item = await self._active(organization, replay)
        return ReplayDetail(
            item.summary,
            item.report,
            item.objections,
            Permission.REPLAY_PUBLISH in context.permissions,
            Permission.MOMENT_PROPOSE in context.permissions,
        )

    async def active_for_call(
        self, actor: UUID, organization: UUID, simulation: UUID
    ) -> ReplaySummary | None:
        await self._authorize(actor, organization, Permission.REPLAY_PUBLISH)
        replay = await self._repo.active_replay(organization, simulation)
        return replay.summary if replay else None

    async def publish(
        self,
        actor: UUID,
        organization: UUID,
        replay_id: UUID,
        simulation: UUID,
        participant: UUID | None,
        title: str,
        at: datetime,
    ) -> ReplaySummary:
        text(title, 160)
        context = await self._authorize(actor, organization, Permission.REPLAY_PUBLISH, write=True)
        own = await self._organizations.own_membership(actor, organization)
        assert own is not None
        participant = participant or own.id
        member = await self._organizations.get_member(organization, participant)
        if (
            member is None
            or not member.active
            or (member.id != own.id and Role.SDR not in member.roles)
            or Role.CANDIDATE in member.roles
        ):
            raise ResourceNotFound("El participante no está disponible para compartir.")
        existing = await self._repo.get_replay(organization, replay_id)
        if existing is not None:
            if (
                existing.summary.simulation_id,
                existing.summary.published_by,
                existing.summary.title,
                existing.summary.participant_membership_id,
            ) != (simulation, actor, title, participant):
                raise Conflict("El identificador ya corresponde a otro replay.")
            if existing.summary.revoked_at is not None:
                raise Conflict("Un replay retirado no puede reactivarse. Crea otra publicación.")
            return existing.summary
        if await self._repo.active_replay(organization, simulation):
            raise Conflict("La llamada ya tiene un replay compartido.")
        raw = await self._source.load(context, participant, participant == own.id, simulation)
        if raw is None or raw.simulation.participant_membership_id != participant:
            raise ResourceNotFound("La llamada no está disponible para este participante.")
        report = await self._reports.project(context, raw)
        version = await self._scenarios.get_version(
            organization, raw.simulation.scenario_version_id
        )
        assert version is not None
        # Pending evaluations are not frozen into a permanently pending spectator screen.
        report = replace(
            report,
            voice_statistics=None,
            evaluation=(
                report.evaluation
                if report.evaluation and report.evaluation.status == "COMPLETED"
                else None
            ),
        )
        effective = effective_replay(raw)
        objections = tuple(
            sorted(
                {
                    str(dict(event.details)["objection_code"])
                    for event in effective.events
                    if event.event_type is EventType.OBJECTION_TRIGGERED
                    and "objection_code" in dict(event.details)
                }
            )
        )
        summary = ReplaySummary(
            replay_id,
            organization,
            simulation,
            report.branch_id,
            raw.simulation.revision,
            participant,
            title,
            member.display_name,
            version.public_brief.sector,
            version.persona.name,
            version.public_brief.offered_product,
            actor,
            at,
        )
        await self._repo.add_replay(
            SharedReplay(
                summary,
                report,
                tuple(TurnReference(t.id, t.branch_id) for t in effective.turns),
                objections,
            )
        )
        await self._organizations.audit(organization, actor, "learning.replay_published", replay_id)
        return summary

    async def revoke(self, actor: UUID, organization: UUID, replay: UUID, at: datetime) -> None:
        await self._authorize(actor, organization, Permission.REPLAY_PUBLISH, write=True)
        item = await self._repo.get_replay(organization, replay)
        if item is None:
            raise ResourceNotFound("El replay no está disponible.")
        if item.summary.revoked_at is None:
            await self._repo.revoke_replay(organization, replay, at)
            await self._organizations.audit(organization, actor, "learning.replay_revoked", replay)

    async def mark(
        self,
        actor: UUID,
        organization: UUID,
        moment_id: UUID,
        replay_id: UUID,
        turn_id: UUID,
        draft: MomentDraft,
        at: datetime,
    ) -> GreatMoment:
        context = await self._authorize(actor, organization, Permission.MOMENT_PROPOSE, write=True)
        replay = await self._active(organization, replay_id)
        turn = next((t for t in replay.report.turns if t.id == turn_id), None)
        reference = next((t for t in replay.turns if t.id == turn_id), None)
        if turn is None or reference is None or turn.speaker is not Speaker.SDR:
            raise ResourceNotFound("Selecciona un turno SDR de la ruta compartida.")
        if draft.objection is not None and draft.objection not in replay.objections:
            raise Conflict("La objeción no figura en la ruta compartida.")
        previous = await self._repo.get_moment(organization, moment_id)
        if previous:
            if (previous.created_by, previous.replay_id, previous.turn_id, previous.draft) != (
                actor,
                replay_id,
                turn_id,
                draft,
            ):
                raise Conflict("El identificador ya corresponde a otro momento.")
            return previous
        publish = Permission.REPLAY_PUBLISH in context.permissions
        item = GreatMoment(
            moment_id,
            organization,
            replay_id,
            replay.summary.simulation_id,
            reference.branch_id,
            turn_id,
            turn.text,
            draft,
            replay.summary.industry,
            replay.summary.persona,
            replay.summary.product,
            MomentStatus.PUBLISHED if publish else MomentStatus.PROPOSED,
            1,
            actor,
            at,
            actor if publish else None,
            at if publish else None,
        )
        await self._repo.add_moment(item)
        await self._organizations.audit(organization, actor, "learning.moment_created", moment_id)
        return item

    async def moderate(
        self,
        actor: UUID,
        organization: UUID,
        moment: UUID,
        revision: int,
        status: MomentStatus,
        at: datetime,
    ) -> GreatMoment:
        await self._authorize(actor, organization, Permission.REPLAY_PUBLISH, write=True)
        item = await self._repo.get_moment(organization, moment)
        if item is None:
            raise ResourceNotFound("El momento no está disponible.")
        await self._active(organization, item.replay_id)
        if status is MomentStatus.PROPOSED or item.status is MomentStatus.WITHDRAWN:
            raise Conflict("Un momento retirado no se reactiva.")
        if item.revision != revision:
            raise Conflict("El momento cambió. Actualiza la biblioteca.")
        if status == item.status:
            return item
        await self._repo.change_moment(organization, moment, revision, status, actor, at)
        await self._organizations.audit(organization, actor, "learning.moment_moderated", moment)
        result = await self._repo.get_moment(organization, moment)
        assert result is not None
        return result

    async def _active(self, organization: UUID, replay: UUID) -> SharedReplay:
        item = await self._repo.get_replay(organization, replay)
        if item is None or item.summary.revoked_at is not None:
            raise ResourceNotFound("El replay ya no está compartido o no tienes acceso.")
        return item
