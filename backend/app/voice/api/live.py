"""Authenticated single-call transport for continuous, transient voice."""

import asyncio
import io
import time
import wave
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import Literal, Protocol
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import Field, StrictBool, ValidationError

from app.coaching.domain.models import CoachMode
from app.identity.domain.models import VerifiedIdentity
from app.organizations.domain.roles import Role
from app.scenarios.domain.models import ScenarioVersion, utc_now
from app.shared.errors import (
    AccessDenied,
    AuthenticationRequired,
    Conflict,
    DependencyUnavailable,
    InvalidInput,
    RateLimitExceeded,
    ResourceNotFound,
)
from app.shared.http.json import parse_json
from app.shared.http.websocket import receive_json
from app.shared.telemetry.context import activity_scope
from app.simulations.api.schemas import (
    RealtimeAuthentication,
    RealtimePing,
    SimulationSessionResponse,
    StrictModel,
)
from app.simulations.application.live_prospect import PreparedVoiceProspect, VoiceProspectSelector
from app.simulations.application.service import SimulationExperience
from app.simulations.domain.models import SimulationReplay, SimulationStatus
from app.voice.application.workflow import VoiceSession, VoiceWorkflow
from app.voice.domain.models import MAX_CAPTURE_MS, AudioCapture, SynthesizedSpeech

SAMPLE_RATE = 16_000
BYTE_RATE = SAMPLE_RATE * 2
MAX_FRAME = 8_192
MAX_PCM = MAX_CAPTURE_MS * BYTE_RATE // 1000
MAX_SOCKET_SECONDS = 600
MAX_REPLY_MS = 15_000
MAX_CACHED_AUDIO_BYTES = 8 * 1024 * 1024
_MALFORMED = "El mensaje de voz en directo no es válido. Continúa por texto."
_UNAVAILABLE = "La voz en directo no está disponible. Continúa por texto."


class LiveVoiceAccess(Protocol):
    async def verify(self, token: str) -> VerifiedIdentity: ...

    def voice_session(
        self, token: str, *, regular_practice: bool = False
    ) -> AbstractAsyncContextManager[VoiceSession]: ...

    async def take_live_voice_turn(
        self,
        token: str,
        organization_id: UUID,
        simulation_id: UUID,
        command_id: UUID,
        expected_revision: int,
        audio: AudioCapture,
        speech: VoiceWorkflow,
        on_prepared: Callable[[], Awaitable[None]],
        deliver: Callable[[UUID, str], Awaitable[bool]],
        prospect: PreparedVoiceProspect,
        confirmed_replay: SimulationReplay,
    ) -> None: ...

    async def live_voice_version(
        self, token: str, organization_id: UUID, simulation_id: UUID
    ) -> ScenarioVersion: ...

    async def end_live_voice(
        self, token: str, organization_id: UUID, simulation_id: UUID, expected_revision: int
    ) -> SimulationExperience: ...


class VoiceSlot(Protocol):
    def reserve(self, seconds: int) -> AbstractAsyncContextManager[None]: ...


class LiveTurn(StrictModel):
    type: Literal["turn"]
    command_id: UUID
    expected_revision: int = Field(strict=True, ge=1)


class Playback(StrictModel):
    type: Literal["playback"]
    command_id: UUID
    completed: StrictBool


class Finish(StrictModel):
    type: Literal["stop", "hangup"]


class CallAudio:
    """Keep approved WAVs in one authenticated call, under a fixed byte budget."""

    def __init__(self, workflow: VoiceWorkflow) -> None:
        self._workflow = workflow
        self._clips: dict[str, SynthesizedSpeech] = {}
        self._size = 0

    async def speak(self, text: str) -> SynthesizedSpeech:
        existing = self._clips.get(text)
        if existing is not None:
            return existing
        audio = await self._workflow.synthesize_preview(text)
        if (
            audio.duration_ms <= MAX_REPLY_MS
            and self._size + len(audio.content) <= MAX_CACHED_AUDIO_BYTES
        ):
            self._clips[text] = audio
            self._size += len(audio.content)
        return audio


class LiveVoice:
    def __init__(
        self,
        access: LiveVoiceAccess,
        workflow: VoiceWorkflow,
        slots: VoiceSlot,
        organizations: frozenset[UUID],
        allowed_origins: tuple[str, ...],
        selector: VoiceProspectSelector,
    ) -> None:
        self._access = access
        self._workflow = workflow
        self._slots = slots
        self._organizations = organizations
        self._origins = allowed_origins
        self._selector = selector

    async def available(
        self, organization: UUID, session: VoiceSession, experience: SimulationExperience
    ) -> bool:
        current = experience.replay.simulation
        if (
            organization not in self._organizations
            or current.status is not SimulationStatus.RUNNING
            or current.coach_mode is not CoachMode.OFF
        ):
            return False
        member = await session.organizations.own_membership(session.actor, organization)
        return bool(
            member
            and member.active
            and member.id == current.participant_membership_id
            and Role.CANDIDATE not in member.roles
        )

    async def serve(self, websocket: WebSocket, organization: UUID, simulation: UUID) -> None:
        if (
            websocket.headers.get("origin") not in self._origins
            or organization not in self._organizations
        ):
            await websocket.close(code=4403)
            return
        await websocket.accept()
        try:
            async with asyncio.timeout(10):
                authentication = RealtimeAuthentication.model_validate(
                    await receive_json(websocket, max_bytes=10_000)
                )
                token = authentication.access_token
                identity = await self._access.verify(token)
                current = await self._current(token, organization, simulation, require_input=True)
            if current.replay.simulation.status is not SimulationStatus.RUNNING:
                raise Conflict("La práctica ya no está activa.")
            if current.replay.simulation.coach_mode is not CoachMode.OFF:
                raise Conflict("Desactiva el coach para usar la voz en directo.")
            authorized_for = (identity.expires_at - utc_now()).total_seconds()
            async with (
                self._slots.reserve(MAX_SOCKET_SECONDS + 15),
                asyncio.timeout(max(0, min(MAX_SOCKET_SECONDS, authorized_for))),
            ):
                version = await self._access.live_voice_version(token, organization, simulation)
                sounds = CallAudio(self._workflow)
                clock = asyncio.get_running_loop().time
                startup_deadline = clock() + 30
                async with asyncio.timeout_at(startup_deadline):
                    prospect = await self._selector.prepare(version)
                    for text in prospect.prewarm_phrases():
                        await sounds.speak(text)
                try:
                    async with asyncio.timeout_at(min(startup_deadline, clock() + 4)):
                        for text in prospect.optional_prewarm_phrases():
                            await sounds.speak(text)
                except (DependencyUnavailable, TimeoutError):
                    # The normal on-demand synthesis path can still serve these replies.
                    pass
                current = await self._current(token, organization, simulation, require_input=True)
                if current.replay.simulation.status is not SimulationStatus.RUNNING:
                    raise Conflict("La práctica ya no está activa.")
                await websocket.send_json(
                    {
                        "type": "ready",
                        "revision": current.replay.simulation.revision,
                        "input_sample_rate": SAMPLE_RATE,
                    }
                )
                finish: Finish | None
                while True:
                    async with asyncio.timeout(90):
                        incoming = await _receive_turn(websocket)
                    if isinstance(incoming, Finish):
                        finish = incoming
                        if finish.type == "stop":
                            break
                    else:
                        frame, audio = incoming
                        current, finish = await self._turn(
                            websocket,
                            token,
                            organization,
                            simulation,
                            frame,
                            audio,
                            prospect,
                            sounds,
                            current.replay,
                        )
                    if finish is not None and finish.type == "hangup":
                        # The turn has committed before ending, including an interrupted reply.
                        current = await self._access.end_live_voice(
                            token, organization, simulation, current.replay.simulation.revision
                        )
                    await _send_session(websocket, current)
                    if (
                        finish is not None
                        or current.replay.simulation.status is SimulationStatus.ENDED
                    ):
                        break
            await websocket.close(code=1000)
        except WebSocketDisconnect:
            return
        except (ValidationError, InvalidInput):
            await _fail(websocket, _MALFORMED, 4400)
        except TimeoutError:
            await _fail(
                websocket, "La voz en directo ha agotado su tiempo. Continúa por texto.", 4408
            )
        except (AuthenticationRequired, AccessDenied, ResourceNotFound):
            await _fail(websocket, _UNAVAILABLE, 4403)
        except RateLimitExceeded as error:
            await _fail(websocket, str(error), 4429)
        except Conflict as error:
            await _fail(websocket, str(error), 4409)
        except DependencyUnavailable:
            await _fail(websocket, _UNAVAILABLE, 1013)

    async def _current(
        self, token: str, organization: UUID, simulation: UUID, *, require_input: bool
    ) -> SimulationExperience:
        async with self._access.voice_session(token, regular_practice=True) as session:
            return await session.calls.experience(
                session.actor, organization, simulation, require_input=require_input
            )

    async def _turn(
        self,
        websocket: WebSocket,
        token: str,
        organization: UUID,
        simulation: UUID,
        frame: LiveTurn,
        audio: AudioCapture,
        prospect: PreparedVoiceProspect,
        sounds: CallAudio,
        confirmed_replay: SimulationReplay,
    ) -> tuple[SimulationExperience, Finish | None]:
        disconnected = False
        finish: Finish | None = None

        async def notify_prepared() -> None:
            nonlocal disconnected
            try:
                await websocket.send_json({"type": "state", "state": "thinking"})
            except WebSocketDisconnect:
                disconnected = True

        async def deliver(branch: UUID, text: str) -> bool:
            nonlocal disconnected, finish
            if disconnected:
                return False
            result = await self._deliver(
                websocket, token, organization, simulation, frame, branch, text, sounds
            )
            if isinstance(result, Finish):
                finish = result
                return False
            if result is None:
                disconnected = True
                return False
            return result

        with activity_scope(organization_id=organization, simulation_id=simulation):
            await websocket.send_json({"type": "state", "state": "transcribing"})
            await self._access.take_live_voice_turn(
                token,
                organization,
                simulation,
                frame.command_id,
                frame.expected_revision,
                audio,
                self._workflow,
                notify_prepared,
                deliver,
                prospect,
                confirmed_replay,
            )
        if disconnected:
            raise WebSocketDisconnect(code=1000)
        return await self._current(token, organization, simulation, require_input=False), finish

    async def _deliver(
        self,
        websocket: WebSocket,
        token: str,
        organization: UUID,
        simulation: UUID,
        frame: LiveTurn,
        branch: UUID,
        text: str,
        sounds: CallAudio,
    ) -> bool | Finish | None:
        audio = await sounds.speak(text)
        if audio.duration_ms > MAX_REPLY_MS:
            raise DependencyUnavailable("La respuesta supera el límite de voz en directo.")
        async with self._access.voice_session(token, regular_practice=True) as session:
            current = await session.calls.live_state(session.actor, organization, simulation)
        if (
            current.revision != frame.expected_revision
            or current.active_branch_id != branch
            or current.status is not SimulationStatus.RUNNING
            or current.coach_mode is not CoachMode.OFF
        ):
            raise Conflict("La práctica ha avanzado. Recupera la llamada por texto.")
        try:
            command = str(frame.command_id)
            await websocket.send_json(
                {
                    "type": "reply",
                    "command_id": command,
                    "mime_type": audio.mime_type,
                    "byte_count": len(audio.content),
                    "duration_ms": audio.duration_ms,
                }
            )
            for offset in range(0, len(audio.content), MAX_FRAME):
                await websocket.send_bytes(audio.content[offset : offset + MAX_FRAME])
            sent_at = time.monotonic()
            await websocket.send_json({"type": "reply_end", "command_id": command})
            async with asyncio.timeout(audio.duration_ms / 1000 + 5):
                return await _receive_playback(
                    websocket, frame.command_id, audio.duration_ms, sent_at
                )
        except WebSocketDisconnect:
            return None


async def _receive_turn(websocket: WebSocket) -> tuple[LiveTurn, AudioCapture] | Finish:
    content = bytearray()
    frames = 0
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1000))
        chunk = message.get("bytes")
        if chunk is not None:
            frames += 1
            if (
                not chunk
                or len(chunk) > MAX_FRAME
                or len(chunk) % 2
                or len(content) + len(chunk) > MAX_PCM
                or frames > 1500
            ):
                raise InvalidInput(_MALFORMED)
            content.extend(chunk)
            continue
        raw = message.get("text")
        if not isinstance(raw, str) or len(raw.encode("utf-8")) > 256:
            raise InvalidInput(_MALFORMED)
        payload = parse_json(raw)
        if await _ping(websocket, payload):
            continue
        if isinstance(payload, dict) and payload.get("type") in ("stop", "hangup"):
            return Finish.model_validate(payload)
        return LiveTurn.model_validate(payload), _capture(content)


def _capture(content: bytearray) -> AudioCapture:
    duration_ms = len(content) * 1000 // BYTE_RATE
    if not 250 <= duration_ms <= MAX_CAPTURE_MS or len(content) % 2:
        raise InvalidInput(_MALFORMED)
    stream = io.BytesIO()
    with wave.open(stream, "wb") as track:
        track.setnchannels(1)
        track.setsampwidth(2)
        track.setframerate(SAMPLE_RATE)
        track.writeframes(content)
    return AudioCapture(stream.getvalue(), "audio/wav", duration_ms)


async def _receive_playback(
    websocket: WebSocket,
    command: UUID,
    duration_ms: int,
    sent_at: float,
) -> bool | Finish:
    while True:
        payload = await receive_json(websocket, max_bytes=256)
        try:
            if await _ping(websocket, payload):
                continue
            if isinstance(payload, dict) and payload.get("type") in ("stop", "hangup"):
                return Finish.model_validate(payload)
            receipt = Playback.model_validate(payload)
        except ValidationError as error:
            raise InvalidInput(_MALFORMED) from error
        if receipt.command_id != command or (
            receipt.completed and (time.monotonic() - sent_at) * 1000 + 120 < duration_ms
        ):
            raise InvalidInput(_MALFORMED)
        return receipt.completed


async def _send_session(websocket: WebSocket, current: SimulationExperience) -> None:
    await websocket.send_json(
        {
            "type": "session",
            "session": SimulationSessionResponse.from_experience(current).model_dump(mode="json"),
        }
    )


async def _ping(websocket: WebSocket, payload: object) -> bool:
    if isinstance(payload, dict) and payload.get("type") == "ping":
        RealtimePing.model_validate(payload)
        await websocket.send_json({"type": "pong"})
        return True
    return False


async def _fail(websocket: WebSocket, message: str, code: int) -> None:
    try:
        await websocket.send_json({"type": "error", "detail": message})
        await websocket.close(code=code)
    except (WebSocketDisconnect, RuntimeError):
        pass
