"""Speech never holds a SQL transaction or changes a simulation by itself."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from app.coaching.domain.models import CoachMode
from app.organizations.application.ports import OrganizationRepository
from app.shared.errors import (
    AccessDenied,
    AuthenticationRequired,
    Conflict,
    DependencyUnavailable,
    RateLimitExceeded,
    ResourceNotFound,
)
from app.simulations.application.service import (
    ConfirmedVoiceContext,
    LiveVoiceHandoff,
    SimulationExperience,
)
from app.simulations.application.turn_workflow import TurnSession
from app.simulations.domain.models import (
    Simulation,
    SimulationStatus,
    SimulationTurn,
    Speaker,
    TurnLease,
)
from app.voice.application.ports import (
    SpeechToTextPort,
    TextToSpeechPort,
    VoiceCallAccess,
    VoiceRepository,
)
from app.voice.domain.models import AudioCapture, SynthesizedSpeech, Transcription, VoiceSegment


@dataclass(frozen=True, slots=True)
class VoiceSession:
    actor: UUID
    calls: VoiceCallAccess
    segments: VoiceRepository
    organizations: OrganizationRepository
    turns: TurnSession | None = None


class VoiceWorkflow:
    def __init__(
        self, stt: SpeechToTextPort, tts: TextToSpeechPort, timeout_seconds: float = 25
    ) -> None:
        self._stt, self._tts, self._timeout = stt, tts, timeout_seconds

    async def synthesize_preview(self, validated_text: str) -> SynthesizedSpeech:
        """Speak a validated, uncommitted reply while its turn reservation is held."""
        try:
            async with asyncio.timeout(self._timeout):
                return await self._tts.synthesize(validated_text)
        except TimeoutError as error:
            raise DependencyUnavailable(
                "La respuesta de voz ha tardado demasiado. Continúa por texto."
            ) from error

    @asynccontextmanager
    async def _wait(
        self,
        transaction: Callable[[], AbstractAsyncContextManager[VoiceSession]],
        organization: UUID,
        simulation: UUID,
        revision: int,
        clock: Callable[[], datetime],
        *,
        enabled: bool = True,
    ) -> AsyncIterator[None]:
        if not enabled:
            yield
            return
        async with transaction() as session:
            lease = await session.calls.begin_wait(
                session.actor, organization, simulation, revision, clock(), self._timeout + 5
            )
        try:
            yield
        finally:
            await self._release_wait(transaction, lease, clock)

    @staticmethod
    async def _release_wait(
        transaction: Callable[[], AbstractAsyncContextManager[VoiceSession]],
        lease: TurnLease,
        clock: Callable[[], datetime],
    ) -> None:
        try:
            async with transaction() as session:
                await session.calls.end_wait(session.actor, lease, clock())
        except (
            AccessDenied,
            AuthenticationRequired,
            Conflict,
            DependencyUnavailable,
            ResourceNotFound,
            RateLimitExceeded,
        ):
            # Revoked access leaves the pause bounded by its durable expiry.
            pass

    async def can_capture(
        self,
        transaction: Callable[[], AbstractAsyncContextManager[VoiceSession]],
        organization: UUID,
        simulation: UUID,
        revision: int,
    ) -> SimulationExperience:
        async with transaction() as session:
            current = await session.calls.experience(
                session.actor, organization, simulation, require_input=True
            )
            _require_capture(current.replay.simulation, revision)
            await _require_capacity(session, organization, simulation)
            return current

    async def transcribe(
        self,
        transaction: Callable[[], AbstractAsyncContextManager[VoiceSession]],
        organization: UUID,
        simulation: UUID,
        revision: int,
        audio: AudioCapture,
        clock: Callable[[], datetime],
    ) -> VoiceSegment:
        initial = await self.can_capture(transaction, organization, simulation, revision)
        started = time.monotonic()
        async with self._wait(transaction, organization, simulation, revision, clock):
            result = await self._transcribe_audio(audio)
        async with transaction() as session:
            # Authorize before acquiring the org lock without locking the simulation first.
            await session.calls.experience(
                session.actor, organization, simulation, require_input=False
            )
            await session.organizations.lock_organization(organization)
            current = await session.calls.experience(
                session.actor, organization, simulation, require_input=True
            )
            return await self._save_capture(
                session,
                initial.replay.simulation,
                current.replay.simulation,
                revision,
                audio,
                result,
                started,
                clock(),
            )

    async def capture_live[T](
        self,
        transaction: Callable[[], AbstractAsyncContextManager[VoiceSession]],
        organization: UUID,
        simulation: UUID,
        revision: int,
        audio: AudioCapture,
        clock: Callable[[], datetime],
        prepare: Callable[[VoiceSession, VoiceSegment, LiveVoiceHandoff], Awaitable[T]],
        confirmed: ConfirmedVoiceContext | None = None,
    ) -> tuple[VoiceSegment, T]:
        """Atomically replace the capture pause with a confirmed capture and pending turn."""
        started = time.monotonic()
        async with transaction() as session:
            initial, lease = await session.calls.begin_live_wait(
                session.actor, organization, simulation, revision, clock(), self._timeout + 5
            )
            if lease is not None:
                _require_capture(initial, revision)
                await _require_capacity(session, organization, simulation)
        if lease is None:
            # Closing the expired call must commit before denying its next capture.
            if initial.coach_mode is not CoachMode.OFF:
                raise Conflict("Desactiva el coach para usar la voz en directo.")
            raise Conflict("La práctica ya no está activa.")

        committed = False
        try:
            result = await self._transcribe_audio(audio)
            saved: tuple[VoiceSegment, T] | None = None
            async with transaction() as session:
                handoff = await session.calls.finish_live_wait(
                    session.actor, lease, clock(), confirmed
                )
                current = handoff.simulation
                if current.status is SimulationStatus.RUNNING:
                    captured = await self._save_capture(
                        session, initial, current, revision, audio, result, started, clock()
                    )
                    saved = captured, await prepare(session, captured, handoff)
            committed = True
            if saved is None:
                raise Conflict("La práctica ya no está activa.")
            return saved
        finally:
            if not committed:
                await self._release_wait(transaction, lease, clock)

    async def _transcribe_audio(self, audio: AudioCapture) -> Transcription:
        try:
            async with asyncio.timeout(self._timeout):
                return await self._stt.transcribe(audio)
        except TimeoutError as error:
            raise DependencyUnavailable(
                "La transcripción ha agotado su tiempo. Continúa por texto."
            ) from error

    @staticmethod
    async def _save_capture(
        session: VoiceSession,
        initial: Simulation,
        current: Simulation,
        revision: int,
        audio: AudioCapture,
        result: Transcription,
        started: float,
        now: datetime,
    ) -> VoiceSegment:
        _require_capture(current, revision)
        if current.active_branch_id != initial.active_branch_id:
            raise Conflict("La llamada ha cambiado de rama. Vuelve a grabar.")
        await _require_capacity(session, current.organization_id, current.id)
        segment = VoiceSegment(
            uuid4(),
            current.organization_id,
            current.id,
            current.active_branch_id,
            "SDR",
            result.text.strip(),
            result.provider,
            result.model,
            audio.mime_type,
            len(audio.content),
            audio.duration_ms,
            result.duration_ms,
            result.confidence,
            int((time.monotonic() - started) * 1000),
            now,
            revision,
        )
        await session.segments.add(segment)
        return segment

    async def synthesize(
        self,
        transaction: Callable[[], AbstractAsyncContextManager[VoiceSession]],
        organization: UUID,
        simulation: UUID,
        turn: UUID,
        clock: Callable[[], datetime],
    ) -> SynthesizedSpeech:
        async with transaction() as session:
            current = await session.calls.experience(
                session.actor, organization, simulation, require_input=False
            )
            message = _prospect_turn(current, turn)
        started = time.monotonic()
        async with self._wait(
            transaction,
            organization,
            simulation,
            current.replay.simulation.revision,
            clock,
            enabled=current.replay.simulation.status is SimulationStatus.RUNNING,
        ):
            try:
                async with asyncio.timeout(self._timeout):
                    audio = await self._tts.synthesize(message.text)
            except TimeoutError as error:
                raise DependencyUnavailable(
                    "No se pudo generar el audio. La respuesta sigue en texto."
                ) from error
        async with transaction() as session:
            await session.calls.experience(
                session.actor, organization, simulation, require_input=False
            )
            await session.organizations.lock_organization(organization)
            current = await session.calls.experience(
                session.actor, organization, simulation, require_input=False
            )
            checked = _prospect_turn(current, turn)
            if checked != message:
                raise Conflict("El turno ya no pertenece a la conversación vigente.")
            await session.segments.add(
                VoiceSegment(
                    uuid4(),
                    organization,
                    simulation,
                    message.branch_id,
                    "PROSPECT",
                    message.text,
                    audio.provider,
                    audio.model,
                    audio.mime_type,
                    len(audio.content),
                    audio.duration_ms,
                    audio.duration_ms,
                    None,
                    int((time.monotonic() - started) * 1000),
                    clock(),
                    current.replay.simulation.revision,
                    turn_id=turn,
                )
            )
        return audio


async def _require_capacity(session: VoiceSession, organization: UUID, simulation: UUID) -> None:
    if await session.segments.count_captures(organization, simulation) >= 100:
        raise Conflict("Has alcanzado el límite de grabaciones. Continúa por texto.")


def _require_capture(simulation: Simulation, revision: int) -> None:
    if (
        simulation.status is not SimulationStatus.RUNNING
        or simulation.coach_intervention_id is not None
        or simulation.clock_paused_at is not None
        or simulation.revision != revision
    ):
        raise Conflict(
            "La llamada no está lista para grabar. Recupera su estado o continúa por texto."
        )


def _prospect_turn(current: SimulationExperience, turn: UUID) -> SimulationTurn:
    message = next((item for item in current.replay.turns if item.id == turn), None)
    if message is None or message.speaker is not Speaker.PROSPECT or not message.text:
        raise ResourceNotFound("El turno de audio no está disponible.")
    if len(message.text) > 4000:
        raise Conflict("La respuesta supera el límite de voz. Sigue disponible en texto.")
    return message
