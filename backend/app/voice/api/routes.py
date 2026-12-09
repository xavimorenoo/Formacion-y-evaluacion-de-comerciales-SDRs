"""One bounded audio capture per authenticated socket; speech is participant-only."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from typing import Annotated, Literal, Protocol
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.scenarios.domain.models import utc_now
from app.shared.errors import (
    AccessDenied,
    AuthenticationRequired,
    Conflict,
    DependencyUnavailable,
    InvalidInput,
    RateLimitExceeded,
    ResourceNotFound,
)
from app.shared.http.websocket import receive_json
from app.shared.telemetry.context import activity_scope
from app.simulations.api.schemas import RealtimeAuthentication
from app.voice.api.live import LiveVoice
from app.voice.application.workflow import VoiceSession, VoiceWorkflow
from app.voice.domain.models import MAX_CAPTURE_BYTES, MAX_CAPTURE_MS, AudioCapture, audio_type


class VoiceSessionAccess(Protocol):
    def voice_session(self, token: str) -> AbstractAsyncContextManager[VoiceSession]: ...


class VoiceConfig(BaseModel):
    stt_mode: Literal["fake", "compatible"]
    tts_mode: Literal["fake", "compatible"]
    max_duration_ms: int = MAX_CAPTURE_MS
    max_bytes: int = MAX_CAPTURE_BYTES
    audio_retained: bool = False
    realtime_enabled: bool = False


class CaptureStart(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["start"]
    expected_revision: int = Field(ge=1)
    mime_type: str = Field(min_length=1, max_length=100)


class CaptureFinish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["finish"]
    duration_ms: int = Field(ge=250, le=MAX_CAPTURE_MS)


def build_voice_router(
    access: VoiceSessionAccess,
    workflow: VoiceWorkflow,
    allowed_origins: tuple[str, ...],
    stt_mode: Literal["fake", "compatible"],
    tts_mode: Literal["fake", "compatible"],
    live: LiveVoice | None = None,
) -> APIRouter:
    router = APIRouter(
        prefix="/v1/organizations/{organization_id}/simulations/{simulation_id}/voice",
        tags=["voice"],
    )
    bearer = HTTPBearer(auto_error=False)
    configuration = VoiceConfig(stt_mode=stt_mode, tts_mode=tts_mode)

    def token(credentials: HTTPAuthorizationCredentials | None) -> str:
        if credentials is None:
            raise AuthenticationRequired("Inicia sesión para continuar.")
        return credentials.credentials

    @router.get("/config")
    async def config(
        organization_id: UUID,
        simulation_id: UUID,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> VoiceConfig:
        async with access.voice_session(token(credentials)) as session:
            experience = await session.calls.experience(
                session.actor, organization_id, simulation_id, require_input=False
            )
            available = live is not None and await live.available(
                organization_id, session, experience
            )
        return configuration.model_copy(update={"realtime_enabled": available})

    @router.websocket("/live")
    async def continuous(websocket: WebSocket, organization_id: UUID, simulation_id: UUID) -> None:
        if live is None:
            await websocket.close(code=4403)
            return
        await live.serve(websocket, organization_id, simulation_id)

    @router.get(
        "/speech/{turn_id}",
        response_class=StreamingResponse,
        responses={200: {"content": {"audio/wav": {}}}},
    )
    async def speech(
        organization_id: UUID,
        simulation_id: UUID,
        turn_id: UUID,
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Response:
        value = token(credentials)
        with activity_scope(organization_id=organization_id, simulation_id=simulation_id):
            job = asyncio.create_task(
                workflow.synthesize(
                    lambda: access.voice_session(value),
                    organization_id,
                    simulation_id,
                    turn_id,
                    utc_now,
                )
            )
        disconnected = asyncio.create_task(_disconnected(request))
        try:
            done, _ = await asyncio.wait({job, disconnected}, return_when=asyncio.FIRST_COMPLETED)
            if disconnected in done:
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)
                return Response(status_code=499, headers={"Cache-Control": "no-store"})
            audio = await job
        finally:
            for pending in (job, disconnected):
                if not pending.done():
                    pending.cancel()
            await asyncio.gather(job, disconnected, return_exceptions=True)

        async def chunks() -> AsyncIterator[bytes]:
            for offset in range(0, len(audio.content), 64 * 1024):
                yield audio.content[offset : offset + 64 * 1024]

        return StreamingResponse(
            chunks(),
            media_type=audio.mime_type,
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Voice-Mode": tts_mode,
                "X-Audio-Duration-Ms": str(audio.duration_ms),
            },
        )

    @router.websocket("/capture")
    async def capture(websocket: WebSocket, organization_id: UUID, simulation_id: UUID) -> None:
        if websocket.headers.get("origin") not in allowed_origins:
            await websocket.close(code=4403)
            return
        await websocket.accept()
        content = bytearray()
        try:
            async with asyncio.timeout(10):
                authentication = RealtimeAuthentication.model_validate(await _json(websocket))
                start = CaptureStart.model_validate(await _json(websocket))
                mime = audio_type(start.mime_type)
                await workflow.can_capture(
                    lambda: access.voice_session(authentication.access_token),
                    organization_id,
                    simulation_id,
                    start.expected_revision,
                )
            await websocket.send_json({"type": "ready", **configuration.model_dump()})
            async with asyncio.timeout(45):
                while True:
                    frame = await websocket.receive()
                    if frame["type"] == "websocket.disconnect":
                        return
                    chunk = frame.get("bytes")
                    if chunk is not None:
                        if (
                            not chunk
                            or len(chunk) > 64 * 1024
                            or len(content) + len(chunk) > MAX_CAPTURE_BYTES
                        ):
                            raise InvalidInput(
                                "La grabación supera los límites. Continúa por texto."
                            )
                        content.extend(chunk)
                        continue
                    raw = frame.get("text")
                    if not isinstance(raw, str) or len(raw) > 200:
                        raise InvalidInput("El mensaje de voz no es válido.")
                    finish = CaptureFinish.model_validate_json(raw)
                    break
            await websocket.send_json({"type": "transcribing"})
            with activity_scope(organization_id=organization_id, simulation_id=simulation_id):
                job = asyncio.create_task(
                    workflow.transcribe(
                        lambda: access.voice_session(authentication.access_token),
                        organization_id,
                        simulation_id,
                        start.expected_revision,
                        AudioCapture(bytes(content), mime, finish.duration_ms),
                        utc_now,
                    )
                )
            disconnected = asyncio.create_task(websocket.receive())
            try:
                done, _ = await asyncio.wait(
                    {job, disconnected}, return_when=asyncio.FIRST_COMPLETED
                )
                if disconnected in done:
                    job.cancel()
                    await asyncio.gather(job, return_exceptions=True)
                    return
                segment = await job
            finally:
                for pending in (job, disconnected):
                    if not pending.done():
                        pending.cancel()
                await asyncio.gather(job, disconnected, return_exceptions=True)
            await websocket.send_json(
                {
                    "type": "transcript",
                    "capture_id": str(segment.id),
                    "text": segment.text,
                    "duration_ms": segment.duration_ms,
                    "provider_duration_ms": segment.provider_duration_ms,
                    "confidence": segment.confidence,
                    "latency_ms": segment.latency_ms,
                    "mode": stt_mode,
                }
            )
            await websocket.close(code=1000)
        except WebSocketDisconnect:
            return
        except (ValidationError, InvalidInput):
            await _error(websocket, "La grabación no es válida. Continúa por texto.", 4400)
        except RateLimitExceeded as error:
            await _error(websocket, str(error), 4429)
        except TimeoutError:
            await _error(websocket, "La grabación ha agotado su tiempo. Continúa por texto.", 4408)
        except (AuthenticationRequired, AccessDenied, ResourceNotFound) as error:
            await _error(websocket, str(error), 4403)
        except (Conflict, DependencyUnavailable) as error:
            await _error(websocket, str(error), 4409)
        finally:
            content.clear()

    return router


async def _json(websocket: WebSocket) -> object:
    return await receive_json(websocket, max_bytes=10_000)


async def _disconnected(request: Request) -> None:
    while True:
        if (await request.receive())["type"] == "http.disconnect":
            return


async def _error(websocket: WebSocket, detail: str, code: int) -> None:
    try:
        await websocket.send_json({"type": "error", "detail": detail})
        await websocket.close(code=code)
    except (WebSocketDisconnect, RuntimeError):
        pass
