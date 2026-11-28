"""Authenticated HTTP and WebSocket delivery for text simulations."""

import asyncio
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.ai.application.contracts import LLMFailure
from app.coaching.application.service import CoachingService
from app.identity.domain.models import VerifiedIdentity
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
from app.shared.http.session import (
    RealtimeSessionAccess,
    RequestServices,
    SessionDependency,
)
from app.shared.http.websocket import receive_json
from app.simulations.api.schemas import (
    BriefingResponse,
    CoachingRequest,
    EndSimulationRequest,
    PracticeSummaryResponse,
    RealtimeAuthentication,
    RealtimePing,
    RealtimeSync,
    RealtimeTurn,
    SimulationSessionResponse,
    StartSimulationRequest,
    TrainingCatalogResponse,
)
from app.simulations.application.service import (
    SimulationExperience,
    SimulationRunner,
    TurnInProgress,
)
from app.simulations.application.training import TrainingCatalog
from app.simulations.domain.models import SimulationStatus, active_elapsed

_DOMAIN_ERRORS = (
    AuthenticationRequired,
    AccessDenied,
    ResourceNotFound,
    Conflict,
    InvalidInput,
    DependencyUnavailable,
    RateLimitExceeded,
)


def build_simulation_router(
    dependency: SessionDependency,
    realtime: RealtimeSessionAccess,
    allowed_origins: tuple[str, ...],
) -> APIRouter:
    router = APIRouter(prefix="/v1/organizations/{organization_id}", tags=["simulations"])

    @router.get("/training")
    async def catalog(
        organization_id: UUID,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> TrainingCatalogResponse:
        entries = await TrainingCatalog(services.scenarios, services.organizations).catalog(
            services.user.id, organization_id
        )
        return TrainingCatalogResponse(
            scenarios=[PracticeSummaryResponse.from_domain(item) for item in entries]
        )

    @router.get("/training/{scenario_id}")
    async def briefing(
        organization_id: UUID,
        scenario_id: UUID,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
        version_id: UUID | None = None,
    ) -> BriefingResponse:
        value = await TrainingCatalog(services.scenarios, services.organizations).briefing(
            services.user.id, organization_id, scenario_id, version_id
        )
        return BriefingResponse.from_domain(value)

    @router.post("/simulations", status_code=201)
    async def start(
        organization_id: UUID,
        body: StartSimulationRequest,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> SimulationSessionResponse:
        runner = _runner(services)
        started = await runner.start(
            services.user.id,
            organization_id,
            body.scenario_version_id,
            body.pain_hypothesis.strip(),
            secrets.randbits(31),
            utc_now(),
            body.coach_mode,
        )
        experience = await runner.experience(
            services.user.id, organization_id, started.simulation.id
        )
        return SimulationSessionResponse.from_experience(experience)

    @router.get("/simulations/{simulation_id}")
    async def session(
        organization_id: UUID,
        simulation_id: UUID,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> SimulationSessionResponse:
        runner = _runner(services)
        await runner.expire_due(services.user.id, organization_id, simulation_id, utc_now())
        experience = await runner.experience(services.user.id, organization_id, simulation_id)
        return SimulationSessionResponse.from_experience(experience)

    @router.post("/simulations/{simulation_id}/end")
    async def end(
        organization_id: UUID,
        simulation_id: UUID,
        body: EndSimulationRequest,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> SimulationSessionResponse:
        runner = _runner(services)
        await runner.end(
            services.user.id,
            organization_id,
            simulation_id,
            body.expected_revision,
            utc_now(),
        )
        experience = await runner.experience(services.user.id, organization_id, simulation_id)
        return SimulationSessionResponse.from_experience(experience)

    @router.post("/simulations/{simulation_id}/coach")
    async def coaching_action(
        organization_id: UUID,
        simulation_id: UUID,
        body: CoachingRequest,
        services: Annotated[RequestServices, Depends(dependency, scope="function")],
    ) -> SimulationSessionResponse:
        if services.coaching is None:
            raise DependencyUnavailable("El coach no está configurado.")
        await CoachingService(
            services.simulations,
            services.coaching,
            services.organizations,
        ).act(
            services.user.id,
            organization_id,
            simulation_id,
            body.command_id,
            body.expected_revision,
            body.action,
            utc_now(),
            body.intervention_id,
            body.mode,
        )
        experience = await _runner(services).experience(
            services.user.id,
            organization_id,
            simulation_id,
        )
        return SimulationSessionResponse.from_experience(experience)

    @router.websocket("/simulations/{simulation_id}/live")
    async def live(
        websocket: WebSocket,
        organization_id: UUID,
        simulation_id: UUID,
    ) -> None:
        origin = websocket.headers.get("origin")
        if origin not in allowed_origins:
            await websocket.close(code=4403, reason="Origen no permitido.")
            return
        await websocket.accept()
        try:
            async with asyncio.timeout(10):
                authentication = RealtimeAuthentication.model_validate(
                    await receive_json(websocket)
                )
            identity = await realtime.verify(authentication.access_token)
            experience = await _send_current(
                websocket, realtime, identity, organization_id, simulation_id
            )
        except TimeoutError:
            await websocket.close(code=4401, reason="Autenticación no recibida.")
            return
        except WebSocketDisconnect:
            # Navigation may close the socket while authentication/current state is awaited.
            return
        except (ValidationError, *_DOMAIN_ERRORS) as error:
            await _send_error(websocket, error)
            await websocket.close(code=4401, reason="Autenticación rechazada.")
            return

        if (
            experience.replay.simulation.status is SimulationStatus.ENDED
            and experience.replay.simulation.coach_intervention_id is None
        ):
            await websocket.close(code=1000, reason="La simulación ha finalizado.")
            return

        try:
            while True:
                remaining = (identity.expires_at - utc_now()).total_seconds()
                if remaining <= 0:
                    await websocket.close(code=4401, reason="La sesión ha caducado.")
                    return
                wait_seconds = _time_until_deadline(experience)
                wait_seconds = (
                    min(remaining, wait_seconds) if wait_seconds is not None else remaining
                )
                try:
                    async with asyncio.timeout(max(0.01, wait_seconds)):
                        payload: object = await receive_json(websocket)
                except TimeoutError:
                    if identity.expires_at <= utc_now():
                        await websocket.close(code=4401, reason="La sesión ha caducado.")
                        return
                    experience = await _expire_current(
                        realtime, identity, organization_id, simulation_id
                    )
                    await websocket.send_json(
                        {"type": "session", "session": _response_data(experience)}
                    )
                    if (
                        experience.replay.simulation.status is SimulationStatus.ENDED
                        and experience.replay.simulation.coach_intervention_id is None
                    ):
                        await websocket.close(code=1000, reason="Tiempo de llamada agotado.")
                        return
                    continue
                except InvalidInput as error:
                    await _send_error(websocket, error)
                    continue
                if identity.expires_at <= utc_now():
                    await websocket.close(code=4401, reason="La sesión ha caducado.")
                    return
                if isinstance(payload, dict) and payload.get("type") == "ping":
                    try:
                        RealtimePing.model_validate(payload)
                        await websocket.send_json({"type": "pong"})
                    except ValidationError as error:
                        await _send_error(websocket, error)
                    continue
                if isinstance(payload, dict) and payload.get("type") == "sync":
                    try:
                        RealtimeSync.model_validate(payload)
                        experience = await _send_current(
                            websocket, realtime, identity, organization_id, simulation_id
                        )
                    except (ValidationError, *_DOMAIN_ERRORS) as error:
                        await _send_error(websocket, error)
                    continue
                try:
                    turn = RealtimeTurn.model_validate(payload)
                    await realtime.take_turn(
                        identity,
                        organization_id,
                        simulation_id,
                        turn.command_id,
                        turn.expected_revision,
                        turn.text.strip(),
                        **(
                            {"voice_capture_id": turn.voice_capture_id}
                            if turn.voice_capture_id is not None
                            else {}
                        ),
                    )
                    async with realtime.services(identity) as services:
                        runner = _runner(services)
                        experience = await runner.experience(
                            services.user.id, organization_id, simulation_id
                        )
                    await websocket.send_json(
                        {
                            "type": "session",
                            "session": _response_data(experience),
                        }
                    )
                    if (
                        experience.replay.simulation.status is SimulationStatus.ENDED
                        and experience.replay.simulation.coach_intervention_id is None
                    ):
                        await websocket.close(code=1000, reason="La simulación ha finalizado.")
                        return
                except LLMFailure as error:
                    try:
                        experience = await _expire_current(
                            realtime, identity, organization_id, simulation_id
                        )
                        await _send_error(websocket, error, experience)
                    except _DOMAIN_ERRORS as recovery_error:
                        await _send_error(websocket, recovery_error)
                        await websocket.close(code=4401, reason="La sesión no está disponible.")
                        return
                except (ValidationError, *_DOMAIN_ERRORS) as error:
                    await _send_error(websocket, error)
        except WebSocketDisconnect:
            return

    return router


def _runner(services: RequestServices) -> SimulationRunner:
    return SimulationRunner(
        services.simulations,
        services.scenarios,
        services.organizations,
        services.analyzer,
        services.prospect,
        provider_mode=services.provider_mode,
        coach_policy=services.coach_policy,
        assessment_access=services.assessment_access,
    )


async def _send_current(
    websocket: WebSocket,
    realtime: RealtimeSessionAccess,
    identity: VerifiedIdentity,
    organization_id: UUID,
    simulation_id: UUID,
) -> SimulationExperience:
    async with realtime.services(identity) as services:
        runner = _runner(services)
        await runner.expire_due(services.user.id, organization_id, simulation_id, utc_now())
        experience = await runner.experience(services.user.id, organization_id, simulation_id)
    await websocket.send_json(
        {
            "type": "ready",
            "session": _response_data(experience),
        }
    )
    return experience


async def _expire_current(
    realtime: RealtimeSessionAccess,
    identity: VerifiedIdentity,
    organization_id: UUID,
    simulation_id: UUID,
) -> SimulationExperience:
    async with realtime.services(identity) as services:
        runner = _runner(services)
        await runner.expire_due(services.user.id, organization_id, simulation_id, utc_now())
        return await runner.experience(services.user.id, organization_id, simulation_id)


def _time_until_deadline(experience: SimulationExperience) -> float | None:
    if experience.replay.simulation.coach_pause_started_at is not None:
        return None
    limit = experience.difficulty.time_limit_seconds
    if limit is None:
        return None
    now = utc_now()
    simulation = experience.replay.simulation
    pause = (
        max(0, (simulation.clock_pause_until - now).total_seconds())
        if simulation.clock_pause_until
        else 0
    )
    return max(0.0, limit - active_elapsed(simulation, now)) + pause


async def _send_error(
    websocket: WebSocket, error: Exception, experience: SimulationExperience | None = None
) -> None:
    message = "El mensaje no es válido." if isinstance(error, ValidationError) else str(error)
    payload: dict[str, object] = {"type": "error", "detail": message}
    if isinstance(error, RateLimitExceeded):
        payload.update(code="rate_limited", retry_after=error.retry_after)
    if isinstance(error, TurnInProgress):
        payload["code"] = "turn_in_progress"
    if experience is not None:
        payload["session"] = _response_data(experience)
    await websocket.send_json(payload)


def _response_data(experience: SimulationExperience) -> dict[str, object]:
    return SimulationSessionResponse.from_experience(experience).model_dump(mode="json")
