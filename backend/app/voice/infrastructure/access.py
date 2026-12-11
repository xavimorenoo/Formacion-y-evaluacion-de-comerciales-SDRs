"""Adapt the established participant authorization and effective replay."""

from datetime import datetime
from uuid import UUID

from app.scenarios.domain.models import utc_now
from app.shared.errors import Conflict, ResourceNotFound
from app.simulations.application.service import (
    ConfirmedVoiceContext,
    LiveVoiceHandoff,
    SimulationExperience,
    SimulationRunner,
)
from app.simulations.domain.models import Simulation, TurnLease
from app.voice.application.ports import VoiceRepository


class RunnerVoiceAccess:
    def __init__(self, runner: SimulationRunner) -> None:
        self._runner = runner

    async def begin_wait(
        self,
        actor: UUID,
        organization: UUID,
        simulation: UUID,
        revision: int,
        now: datetime,
        seconds: float,
    ) -> TurnLease:
        return await self._runner.begin_external_wait(
            actor, organization, simulation, revision, now, seconds
        )

    async def begin_live_wait(
        self,
        actor: UUID,
        organization: UUID,
        simulation: UUID,
        revision: int,
        now: datetime,
        seconds: float,
    ) -> tuple[Simulation, TurnLease | None]:
        return await self._runner.begin_live_voice_wait(
            actor, organization, simulation, revision, now, seconds
        )

    async def end_wait(self, actor: UUID, lease: TurnLease, now: datetime) -> None:
        await self._runner.abandon_turn(actor, lease, now)

    async def finish_live_wait(
        self,
        actor: UUID,
        lease: TurnLease,
        now: datetime,
        confirmed: ConfirmedVoiceContext | None,
    ) -> LiveVoiceHandoff:
        return await self._runner.finish_live_voice_wait(actor, lease, now, confirmed)

    async def live_state(
        self,
        actor: UUID,
        organization: UUID,
        simulation: UUID,
        *,
        expire_at: datetime | None = None,
    ) -> Simulation:
        return await self._runner.live_voice_state(
            actor, organization, simulation, expire_at=expire_at
        )

    async def experience(
        self, actor: UUID, organization: UUID, simulation: UUID, *, require_input: bool
    ) -> SimulationExperience:
        if require_input:
            return await self._runner.input_experience(actor, organization, simulation, utc_now())
        return await self._runner.experience(actor, organization, simulation)


class VoiceTurnAttachment:
    def __init__(self, repository: VoiceRepository, runner: SimulationRunner, actor: UUID) -> None:
        self._repository, self._runner, self._actor = repository, runner, actor

    async def validate(
        self,
        organization: UUID,
        simulation: UUID,
        capture: UUID,
        command: UUID,
        revision: int,
        *,
        already_confirmed: bool = False,
    ) -> None:
        current = await self._runner.own_state(self._actor, organization, simulation, utc_now())
        segment = await self._repository.get(organization, simulation, capture)
        if segment is None or segment.speaker != "SDR":
            raise ResourceNotFound("La grabación no está disponible.")
        if segment.command_id == command:
            return
        if (
            already_confirmed
            or segment.command_id is not None
            or segment.base_revision != revision
            or segment.branch_id != current.active_branch_id
        ):
            raise Conflict("La grabación no pertenece a este turno. Vuelve a grabar o usa texto.")

    async def attach(
        self, organization: UUID, simulation: UUID, capture: UUID, command: UUID
    ) -> None:
        await self._repository.attach(organization, simulation, capture, command)
