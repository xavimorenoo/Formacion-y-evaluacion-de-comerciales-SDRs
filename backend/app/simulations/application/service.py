"""Use cases that run the pure engine through explicit provider and persistence ports."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from app.coaching.domain.models import CoachIntervention, CoachMode
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission, Role
from app.scenarios.application.ports import ScenarioRepository
from app.scenarios.domain.models import DifficultySettings, PublicBrief, ScenarioVersion
from app.shared.errors import AccessDenied, Conflict, DependencyUnavailable, ResourceNotFound
from app.simulations.application.analysis_context import analysis_context
from app.simulations.application.ports import (
    AssessmentAccess,
    CoachPolicyPort,
    ConversationAnalyzer,
    ProspectAgent,
    SimulationRepository,
)
from app.simulations.domain.engine import SimulationEngine
from app.simulations.domain.lineage import effective_replay
from app.simulations.domain.models import (
    AnalysisContext,
    ConversationMessage,
    PendingTurn,
    ProspectAct,
    ProspectPlan,
    Simulation,
    SimulationReplay,
    SimulationStart,
    SimulationStatus,
    StoredCommand,
    TurnLease,
    TurnObservation,
    TurnReceipt,
    active_elapsed,
    command_hash,
)


@dataclass(frozen=True, slots=True)
class SimulationExperience:
    replay: SimulationReplay
    scenario_title: str
    scenario_description: str
    public_brief: PublicBrief
    difficulty: DifficultySettings
    provider_mode: Literal["fake", "compatible"] = "fake"
    intervention: CoachIntervention | None = None


@dataclass(frozen=True, slots=True)
class PreparedTurn:
    pending: PendingTurn
    version: ScenarioVersion
    lease: TurnLease
    base: Simulation
    analysis_context: AnalysisContext


@dataclass(frozen=True, slots=True)
class ConfirmedVoiceContext:
    replay: SimulationReplay
    version: ScenarioVersion

    def matches(self, current: Simulation) -> bool:
        previous = self.replay.simulation
        return (
            previous.id == current.id
            and previous.organization_id == current.organization_id == self.version.organization_id
            and previous.participant_membership_id == current.participant_membership_id
            and previous.scenario_version_id == current.scenario_version_id == self.version.id
            and previous.revision == current.revision
            and previous.active_branch_id == current.active_branch_id
            and previous.turn_index == current.turn_index
            and previous.event_sequence == current.event_sequence
        )


@dataclass(frozen=True, slots=True)
class LiveVoiceHandoff:
    """The simulation and its authorization under the capture transaction's locks."""

    simulation: Simulation
    context: OrganizationContext


class TurnInProgress(Conflict):
    pass


class SimulationRunner:
    def __init__(
        self,
        simulations: SimulationRepository,
        scenarios: ScenarioRepository,
        organizations: OrganizationRepository,
        analyzer: ConversationAnalyzer,
        prospect: ProspectAgent,
        engine: SimulationEngine | None = None,
        provider_mode: Literal["fake", "compatible"] = "fake",
        coach_policy: CoachPolicyPort | None = None,
        assessment_access: AssessmentAccess | None = None,
    ) -> None:
        self._simulations = simulations
        self._scenarios = scenarios
        self._organizations = organizations
        self._analyzer = analyzer
        self._prospect = prospect
        self._engine = engine or SimulationEngine()
        self._access = OrganizationAccess(organizations)
        self._provider_mode = provider_mode
        self._coach_policy = coach_policy
        self._assessment_access = assessment_access

    async def _authorize_simulation(
        self,
        actor: UUID,
        organization: UUID,
        permission: Permission,
        simulation: UUID,
        now: datetime,
    ) -> OrganizationContext:
        try:
            return await self._access.authorize(actor, organization, permission)
        except AccessDenied:
            if self._assessment_access is None:
                raise
            return await self._assessment_access.authorize_simulation(
                actor, organization, simulation, now
            )

    async def start(
        self,
        actor: UUID,
        organization_id: UUID,
        scenario_version_id: UUID,
        pain_hypothesis: str,
        seed: int,
        now: datetime,
        coach_mode: CoachMode = CoachMode.OFF,
    ) -> SimulationStart:
        if coach_mode is CoachMode.ON and self._coach_policy is None:
            raise DependencyUnavailable("La política del coach no está configurada.")
        context = await self._access.authorize(
            actor, organization_id, Permission.SIMULATION_PRACTICE
        )
        await self._scenarios.set_context(context)
        await self._simulations.set_context(context)
        membership = await self._organizations.own_membership(actor, organization_id)
        if membership is None or not membership.active:
            raise ResourceNotFound("La membresía no está disponible.")
        version = await self._scenarios.get_version(organization_id, scenario_version_id)
        if version is None:
            raise ResourceNotFound("La versión del escenario no está disponible.")
        scenario = await self._scenarios.get_scenario(organization_id, version.scenario_id)
        if scenario is None or scenario.archived_at is not None:
            raise Conflict("El escenario debe estar activo para iniciar una práctica.")
        start = self._engine.start(version, membership.id, pain_hypothesis, seed, now, coach_mode)
        await self._simulations.add_start(start)
        await self._organizations.audit(
            organization_id, actor, "simulation.started", start.simulation.id
        )
        return start

    async def take_turn(
        self,
        actor: UUID,
        organization_id: UUID,
        simulation_id: UUID,
        client_command_id: UUID,
        expected_revision: int,
        text: str,
        now: datetime,
    ) -> TurnReceipt:
        prepared = await self.prepare_turn(
            actor, organization_id, simulation_id, client_command_id, expected_revision, text, now
        )
        if isinstance(prepared, TurnReceipt):
            return prepared
        observation = await self._analyzer.analyze(text, prepared.analysis_context)
        prepared = apply_observation(prepared, observation, self._engine)
        plan = await self._prospect.respond(prepared.pending.prospect_context)
        return await self.accept_turn(actor, prepared, plan, now)

    async def prepare_turn(
        self,
        actor: UUID,
        organization_id: UUID,
        simulation_id: UUID,
        client_command_id: UUID,
        expected_revision: int,
        text: str,
        now: datetime,
        lease_seconds: float = 20,
        *,
        continuous_voice: bool = False,
        confirmed_voice: ConfirmedVoiceContext | None = None,
    ) -> PreparedTurn | TurnReceipt:
        context = await self._authorize_simulation(
            actor, organization_id, Permission.SIMULATION_PRACTICE, simulation_id, now
        )
        await self._simulations.set_context(context)
        digest = command_hash(expected_revision, text)
        existing = await self._simulations.get_command(
            organization_id, simulation_id, client_command_id
        )
        if existing is not None:
            return _idempotent_result(existing, digest)
        simulation = await self._simulations.get(organization_id, simulation_id, for_update=True)
        if simulation is None:
            raise ResourceNotFound("La simulación no está disponible.")
        if continuous_voice and simulation.coach_mode is not CoachMode.OFF:
            raise Conflict("Desactiva el coach para usar la voz en directo.")
        existing = await self._simulations.get_command(
            organization_id, simulation_id, client_command_id
        )
        if existing is not None:
            return _idempotent_result(existing, digest)
        lease = await self._simulations.get_lease(organization_id, simulation_id)
        if lease is not None:
            if lease.command_id == client_command_id and lease.input_hash != digest:
                raise Conflict("El identificador del comando ya se utilizó con otro contenido.")
            if lease.expires_at > now:
                raise TurnInProgress("Hay un turno en proceso. Espera y recupera la llamada.")
            await self._simulations.release_turn(lease, now)
            recovered = await self._simulations.get(organization_id, simulation_id)
            if recovered is None:
                raise ResourceNotFound("La simulación no está disponible.")
            simulation = recovered
        return await self._reserve_prepared_turn(
            context,
            simulation,
            client_command_id,
            expected_revision,
            text,
            digest,
            now,
            lease_seconds,
            confirmed_voice if continuous_voice else None,
        )

    async def prepare_live_voice_turn(
        self,
        handoff: LiveVoiceHandoff,
        client_command_id: UUID,
        expected_revision: int,
        text: str,
        now: datetime,
        lease_seconds: float,
        confirmed_voice: ConfirmedVoiceContext,
    ) -> PreparedTurn:
        simulation, context = handoff.simulation, handoff.context
        digest = command_hash(expected_revision, text)
        existing = await self._simulations.get_command(
            simulation.organization_id, simulation.id, client_command_id
        )
        if existing is not None:
            _idempotent_result(existing, digest)
            raise Conflict("La grabación no pertenece a este turno. Vuelve a grabar o usa texto.")
        return await self._reserve_prepared_turn(
            context,
            simulation,
            client_command_id,
            expected_revision,
            text,
            digest,
            now,
            lease_seconds,
            confirmed_voice,
        )

    async def _reserve_prepared_turn(
        self,
        context: OrganizationContext,
        simulation: Simulation,
        client_command_id: UUID,
        expected_revision: int,
        text: str,
        digest: str,
        now: datetime,
        lease_seconds: float,
        confirmed_voice: ConfirmedVoiceContext | None,
    ) -> PreparedTurn:
        organization_id, simulation_id = simulation.organization_id, simulation.id
        cached_voice = (
            confirmed_voice
            if confirmed_voice is not None
            and Permission.SCENARIO_READ in context.permissions
            and Permission.SIMULATION_READ_OWN in context.permissions
            and confirmed_voice.matches(simulation)
            else None
        )
        if cached_voice is not None:
            # The sealed version and effective replay came from this authenticated socket.
            # The locked row is still authoritative for elapsed time, revision and lease.
            version = cached_voice.version
        else:
            await self._scenarios.set_context(context)
            stored_version = await self._scenarios.get_version(
                organization_id, simulation.scenario_version_id
            )
            if stored_version is None:
                raise ResourceNotFound("La versión sellada no está disponible.")
            version = stored_version
        elapsed = int(active_elapsed(simulation, now))
        observation = TurnObservation(
            elapsed_seconds=max(0, elapsed - simulation.state.active_seconds)
        )
        pending = self._engine.prepare_turn(
            simulation,
            version,
            client_command_id,
            expected_revision,
            text,
            observation,
            now,
        )
        if cached_voice is not None:
            history = cached_voice.replay.turns[-12:]
        else:
            replay = await self._simulations.replay(organization_id, simulation_id)
            history = effective_replay(replay).turns[-12:] if replay is not None else ()
        pending = replace(
            pending,
            prospect_context=replace(
                pending.prospect_context,
                conversation=(
                    *(ConversationMessage(turn.speaker, turn.text[:2000]) for turn in history),
                    ConversationMessage(pending.sdr_turn.speaker, text),
                ),
            ),
        )
        reservation = TurnLease(
            uuid4(),
            organization_id,
            simulation_id,
            client_command_id,
            digest,
            expected_revision,
            now,
            now + timedelta(seconds=lease_seconds),
        )
        await self._simulations.reserve_turn(reservation)
        history_context = pending.prospect_context.conversation[:-1]
        return PreparedTurn(
            pending,
            version,
            reservation,
            simulation,
            analysis_context(
                version, simulation, history_context, pending.prospect_context.reference
            ),
        )

    async def accept_turn(
        self,
        actor: UUID,
        prepared: PreparedTurn,
        plan: ProspectPlan,
        now: datetime,
        *,
        playback_interrupted: bool = False,
    ) -> TurnReceipt:
        lease = prepared.lease
        context = await self._authorize_simulation(
            actor, lease.organization_id, Permission.SIMULATION_PRACTICE, lease.simulation_id, now
        )
        await self._simulations.set_context(context)
        current = await self._simulations.get(
            lease.organization_id, lease.simulation_id, for_update=True
        )
        if current is None:
            raise ResourceNotFound("La simulación no está disponible.")
        existing = await self._simulations.get_command(
            lease.organization_id, lease.simulation_id, lease.command_id
        )
        if existing is not None:
            return _idempotent_result(existing, lease.input_hash)
        active = await self._simulations.get_lease(lease.organization_id, lease.simulation_id)
        if active is None or active.id != lease.id or now >= active.expires_at:
            raise Conflict("La reserva del turno ha caducado. Recupera la llamada.")
        if (
            current.revision != lease.expected_revision
            or current.status is not SimulationStatus.RUNNING
        ):
            raise Conflict("La simulación ha avanzado en otra sesión.")
        await self._simulations.release_turn(lease, now)
        refreshed = await self._simulations.get(lease.organization_id, lease.simulation_id)
        if refreshed is None:
            raise ResourceNotFound("La simulación no está disponible.")
        pending = replace(
            prepared.pending,
            simulation=replace(
                prepared.pending.simulation,
                excluded_seconds=refreshed.excluded_seconds,
                clock_paused_at=None,
                clock_pause_until=None,
            ),
        )
        step = self._engine.complete_turn(
            pending, prepared.version, plan, now, playback_interrupted=playback_interrupted
        )
        if step.simulation.coach_mode is CoachMode.ON:
            if self._coach_policy is None:
                raise DependencyUnavailable("La política del coach no está configurada.")
            step = self._coach_policy(
                step, pending.observation, prepared.base, now, prepared.version
            )
        receipt = TurnReceipt(
            step.simulation.id,
            lease.command_id,
            step.simulation.revision,
            step.simulation.status,
            "" if playback_interrupted else step.turns[-1].text,
            ProspectAct.SILENCE if playback_interrupted else plan.act,
            step.simulation.outcome,
            step.simulation.loss_reason,
        )
        await self._simulations.save_step(
            step,
            lease.command_id,
            lease.input_hash,
            lease.expected_revision,
            pending.sdr_turn.text,
            receipt,
            now,
        )
        if step.simulation.outcome is not None:
            await self._organizations.audit(
                lease.organization_id, actor, "simulation.ended", lease.simulation_id
            )
        return receipt

    async def abandon_turn(self, actor: UUID, lease: TurnLease, now: datetime) -> None:
        context = await self._authorize_simulation(
            actor, lease.organization_id, Permission.SIMULATION_PRACTICE, lease.simulation_id, now
        )
        await self._simulations.set_context(context)
        await self._simulations.get(lease.organization_id, lease.simulation_id, for_update=True)
        await self._simulations.release_turn(lease, now)

    async def end(
        self,
        actor: UUID,
        organization_id: UUID,
        simulation_id: UUID,
        expected_revision: int,
        now: datetime,
    ) -> SimulationReplay:
        context = await self._authorize_simulation(
            actor, organization_id, Permission.SIMULATION_PRACTICE, simulation_id, now
        )
        await self._scenarios.set_context(context)
        await self._simulations.set_context(context)
        simulation = await self._simulations.get(organization_id, simulation_id, for_update=True)
        if simulation is None:
            raise ResourceNotFound("La simulación no está disponible.")
        if simulation.status is SimulationStatus.ENDED:
            replay = await self._simulations.replay(organization_id, simulation_id)
            if replay is None:
                raise ResourceNotFound("La simulación no está disponible.")
            return replay
        lease = await self._simulations.get_lease(organization_id, simulation_id)
        if lease is not None:
            await self._simulations.release_turn(lease, now)
            current = await self._simulations.get(organization_id, simulation_id)
            if current is None:
                raise ResourceNotFound("La simulación no está disponible.")
            simulation = current
        version = await self._scenarios.get_version(organization_id, simulation.scenario_version_id)
        if version is None:
            raise ResourceNotFound("La versión sellada no está disponible.")
        expiration = self._engine.expire_call(simulation, version, now)
        if expiration is not None:
            await self._simulations.save_end(expiration, simulation.revision)
            await self._organizations.audit(
                organization_id, actor, "simulation.ended", simulation_id
            )
            replay = await self._simulations.replay(organization_id, simulation_id)
            if replay is None:
                raise ResourceNotFound("La simulación no está disponible.")
            return replay
        if simulation.revision != expected_revision:
            raise Conflict("La simulación ha avanzado. Recarga antes de finalizarla.")
        ending = self._engine.end_call(simulation, now)
        await self._simulations.save_end(ending, expected_revision)
        await self._organizations.audit(organization_id, actor, "simulation.ended", simulation_id)
        replay = await self._simulations.replay(organization_id, simulation_id)
        if replay is None:
            raise ResourceNotFound("La simulación no está disponible.")
        return replay

    async def expire_due(
        self,
        actor: UUID,
        organization_id: UUID,
        simulation_id: UUID,
        now: datetime,
    ) -> SimulationReplay:
        await self._expire_state(actor, organization_id, simulation_id, now)
        replay = await self._simulations.replay(organization_id, simulation_id)
        if replay is None:
            raise ResourceNotFound("La simulación no está disponible.")
        return replay

    async def _expire_state(
        self, actor: UUID, organization_id: UUID, simulation_id: UUID, now: datetime
    ) -> Simulation:
        context = await self._authorize_simulation(
            actor, organization_id, Permission.SIMULATION_PRACTICE, simulation_id, now
        )
        await self._scenarios.set_context(context)
        await self._simulations.set_context(context)
        simulation = await self._simulations.get(organization_id, simulation_id, for_update=True)
        if simulation is None:
            raise ResourceNotFound("La simulación no está disponible.")
        return await self._expire_locked(actor, simulation, now)

    async def _expire_locked(
        self,
        actor: UUID,
        simulation: Simulation,
        now: datetime,
        version: ScenarioVersion | None = None,
    ) -> Simulation:
        if simulation.status is SimulationStatus.ENDED:
            return simulation
        organization, simulation_id = simulation.organization_id, simulation.id
        if simulation.clock_pause_until is not None and simulation.clock_pause_until <= now:
            lease = await self._simulations.get_lease(organization, simulation_id)
            if lease is not None and lease.expires_at <= now:
                await self._simulations.release_turn(lease, now)
                recovered = await self._simulations.get(organization, simulation_id)
                if recovered is None:
                    raise ResourceNotFound("La simulación no está disponible.")
                simulation = recovered
        if version is None:
            version = await self._scenarios.get_version(
                organization, simulation.scenario_version_id
            )
        if version is None:
            raise ResourceNotFound("La versión sellada no está disponible.")
        expiration = self._engine.expire_call(simulation, version, now)
        if expiration is None:
            return simulation
        await self._simulations.save_end(expiration, simulation.revision)
        await self._organizations.audit(organization, actor, "simulation.ended", simulation_id)
        return expiration.simulation

    async def begin_external_wait(
        self,
        actor: UUID,
        organization: UUID,
        simulation_id: UUID,
        revision: int,
        now: datetime,
        seconds: float,
    ) -> TurnLease:
        """Reserve the existing bounded clock pause without creating a conversation turn."""
        current = await self._expire_state(actor, organization, simulation_id, now)
        return await self._reserve_external_wait(current, revision, now, seconds)

    async def begin_live_voice_wait(
        self,
        actor: UUID,
        organization: UUID,
        simulation_id: UUID,
        revision: int,
        now: datetime,
        seconds: float,
    ) -> tuple[Simulation, TurnLease | None]:
        current = await self.live_voice_state(actor, organization, simulation_id, expire_at=now)
        if (
            current.status is not SimulationStatus.RUNNING
            or current.coach_mode is not CoachMode.OFF
        ):
            return current, None
        lease = await self._reserve_external_wait(current, revision, now, seconds)
        return current, lease

    async def finish_live_voice_wait(
        self,
        actor: UUID,
        lease: TurnLease,
        now: datetime,
        confirmed: ConfirmedVoiceContext | None,
    ) -> LiveVoiceHandoff:
        organization, simulation_id = lease.organization_id, lease.simulation_id
        await self._access.authorize(actor, organization, Permission.SIMULATION_PRACTICE)
        await self._organizations.lock_organization(organization)
        current, context = await self._live_voice_access(
            actor, organization, simulation_id, for_update=True
        )
        if current.status is SimulationStatus.ENDED:
            return LiveVoiceHandoff(current, context)
        if current.coach_mode is not CoachMode.OFF:
            raise Conflict("Desactiva el coach para usar la voz en directo.")
        active = await self._simulations.get_lease(organization, simulation_id)
        if active is None or active.id != lease.id:
            raise Conflict("La llamada ha cambiado. Recupera su estado.")
        await self._simulations.release_turn(lease, now)
        released = await self._simulations.get(organization, simulation_id)
        if released is None:
            raise ResourceNotFound("La simulación no está disponible.")
        version = None
        if (
            confirmed is not None
            and Permission.SCENARIO_READ in context.permissions
            and confirmed.matches(released)
        ):
            version = confirmed.version
        else:
            await self._scenarios.set_context(context)
        simulation = await self._expire_locked(actor, released, now, version)
        return LiveVoiceHandoff(simulation, context)

    async def _reserve_external_wait(
        self, current: Simulation, revision: int, now: datetime, seconds: float
    ) -> TurnLease:
        organization, simulation_id = current.organization_id, current.id
        if (
            current.status is not SimulationStatus.RUNNING
            or current.revision != revision
            or current.coach_intervention_id
        ):
            raise Conflict("La llamada ha cambiado. Recupera su estado.")
        previous = await self._simulations.get_lease(organization, simulation_id)
        if previous is not None:
            if previous.expires_at > now:
                raise TurnInProgress("Hay un turno en proceso. Espera y recupera la llamada.")
            await self._simulations.release_turn(previous, now)
        command = uuid4()
        lease = TurnLease(
            uuid4(),
            organization,
            simulation_id,
            command,
            command_hash(revision, str(command)),
            revision,
            now,
            now + timedelta(seconds=min(30, max(1, seconds))),
        )
        await self._simulations.reserve_turn(lease)
        return lease

    async def input_experience(
        self, actor: UUID, organization: UUID, simulation: UUID, now: datetime
    ) -> SimulationExperience:
        await self._expire_state(actor, organization, simulation, now)
        return await self.experience(actor, organization, simulation)

    async def own_state(
        self, actor: UUID, organization: UUID, simulation_id: UUID, now: datetime
    ) -> Simulation:
        context = await self._authorize_simulation(
            actor, organization, Permission.SIMULATION_READ_OWN, simulation_id, now
        )
        await self._simulations.set_context(context)
        simulation = await self._simulations.get(organization, simulation_id)
        if simulation is None:
            raise ResourceNotFound("La simulación no está disponible.")
        return simulation

    async def live_voice_state(
        self,
        actor: UUID,
        organization: UUID,
        simulation_id: UUID,
        *,
        expire_at: datetime | None = None,
    ) -> Simulation:
        simulation, _ = await self._live_voice_access(actor, organization, simulation_id, expire_at)
        return simulation

    async def _live_voice_access(
        self,
        actor: UUID,
        organization: UUID,
        simulation_id: UUID,
        expire_at: datetime | None = None,
        *,
        for_update: bool = False,
    ) -> tuple[Simulation, OrganizationContext]:
        context, member = await self._access.authorize_member(
            actor, organization, Permission.SIMULATION_PRACTICE
        )
        if Permission.SIMULATION_READ_OWN not in context.permissions:
            raise AccessDenied("No tienes permiso para consultar la práctica.")
        await self._simulations.set_context(context)
        simulation = await self._simulations.get(
            organization, simulation_id, for_update=for_update or expire_at is not None
        )
        if (
            simulation is None
            or member.id != simulation.participant_membership_id
            or Role.CANDIDATE in member.roles
        ):
            raise ResourceNotFound("La práctica no está disponible.")
        if expire_at is not None:
            await self._scenarios.set_context(context)
            simulation = await self._expire_locked(actor, simulation, expire_at)
        return simulation, context

    async def live_voice_version(
        self, actor: UUID, organization: UUID, simulation_id: UUID
    ) -> ScenarioVersion:
        simulation, context = await self._live_voice_access(actor, organization, simulation_id)
        if (
            simulation.status is not SimulationStatus.RUNNING
            or simulation.coach_mode is not CoachMode.OFF
        ):
            raise Conflict("La práctica no está disponible para voz en directo.")
        await self._scenarios.set_context(context)
        version = await self._scenarios.get_version(organization, simulation.scenario_version_id)
        if version is None:
            raise ResourceNotFound("La versión sellada no está disponible.")
        return version

    async def experience(
        self,
        actor: UUID,
        organization_id: UUID,
        simulation_id: UUID,
    ) -> SimulationExperience:
        replay = await self.replay(actor, organization_id, simulation_id)
        context = await self._authorize_simulation(
            actor,
            organization_id,
            Permission.SIMULATION_READ_OWN,
            simulation_id,
            datetime.now().astimezone(),
        )
        await self._scenarios.set_context(context)
        version = await self._scenarios.get_version(
            organization_id, replay.simulation.scenario_version_id
        )
        if version is None:
            raise ResourceNotFound("La versión sellada no está disponible.")
        scenario = await self._scenarios.get_scenario(organization_id, version.scenario_id)
        if scenario is None:
            raise ResourceNotFound("El escenario no está disponible.")
        return SimulationExperience(
            effective_replay(replay),
            scenario.title,
            scenario.description,
            version.public_brief,
            version.difficulty,
            self._provider_mode,
            next(
                (
                    item
                    for item in replay.interventions
                    if item.id == replay.simulation.coach_intervention_id
                ),
                None,
            ),
        )

    async def replay(
        self,
        actor: UUID,
        organization_id: UUID,
        simulation_id: UUID,
    ) -> SimulationReplay:
        context = await self._authorize_simulation(
            actor,
            organization_id,
            Permission.SIMULATION_READ_OWN,
            simulation_id,
            datetime.now().astimezone(),
        )
        await self._simulations.set_context(context)
        result = await self._simulations.replay(organization_id, simulation_id)
        if result is None:
            raise ResourceNotFound("La simulación no está disponible.")
        return result


def apply_observation(
    prepared: PreparedTurn, observation: TurnObservation, engine: SimulationEngine | None = None
) -> PreparedTurn:
    """Rebuild the candidate from its unchanged base, with server-owned elapsed time."""
    observation = replace(
        observation,
        elapsed_seconds=max(
            observation.elapsed_seconds, prepared.pending.observation.elapsed_seconds
        ),
    )
    pending = (engine or SimulationEngine()).prepare_turn(
        prepared.base,
        prepared.version,
        prepared.lease.command_id,
        prepared.lease.expected_revision,
        prepared.pending.sdr_turn.text,
        observation,
        prepared.lease.started_at,
    )
    pending = replace(
        pending,
        prospect_context=replace(
            pending.prospect_context, conversation=prepared.pending.prospect_context.conversation
        ),
    )
    return replace(prepared, pending=pending)


def _idempotent_result(command: StoredCommand, digest: str) -> TurnReceipt:
    if command.input_hash != digest:
        raise Conflict("El identificador del comando ya se utilizó con otro contenido.")
    return command.receipt
