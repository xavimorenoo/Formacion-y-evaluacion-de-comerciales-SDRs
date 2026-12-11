"""Composition root: concrete infrastructure is selected only here."""

import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.analytics.api.benchmark_routes import build_benchmark_router
from app.analytics.api.routes import build_analytics_router
from app.analytics.api.team_routes import build_team_analytics_router
from app.bootstrap.ai import AIProviders
from app.bootstrap.authentication import SessionAccess
from app.bootstrap.infrastructure import Infrastructure
from app.bootstrap.logging import configure_logging
from app.bootstrap.settings import Settings
from app.bootstrap.speech import SpeechProviders
from app.evaluations.api.routes import build_evaluation_router, build_report_router
from app.hiring.api.routes import build_hiring_router
from app.identity.api.routes import build_identity_router
from app.learning.api.routes import build_learning_router
from app.observability.api.routes import build_observability_router
from app.observability.infrastructure.writer import AIRunRecorder
from app.organizations.api.routes import build_organization_router
from app.scenarios.api.generation_routes import build_generation_router
from app.scenarios.api.routes import build_scenario_router
from app.shared.health.api import build_health_router
from app.shared.health.application_probe import ApplicationProbe
from app.shared.health.readiness import CheckReadiness, ReadinessProbe
from app.shared.http.errors import install_error_handlers
from app.shared.http.request_context import RequestContextMiddleware
from app.shared.http.security import SecurityLimitsMiddleware
from app.shared.http.socket_telemetry import SocketTelemetryMiddleware
from app.shared.security.rate_limits import (
    MemoryRateCounter,
    RateCounter,
    RateGuard,
    RedisRateCounter,
)
from app.shared.telemetry.errors import LoggingErrorTracker
from app.shared.telemetry.metrics import Metrics
from app.simulations.api.routes import build_simulation_router
from app.voice.api.live import LiveVoice
from app.voice.api.routes import build_voice_router
from app.voice.application.workflow import VoiceWorkflow
from app.voice.infrastructure.slots import RedisVoiceSlot


def create_app(
    settings: Settings | None = None,
    probes: Sequence[ReadinessProbe] = (),
) -> FastAPI:
    configuration = settings if settings is not None else Settings()
    configure_logging()
    logger = logging.getLogger("pein.lifecycle")
    application_probe = ApplicationProbe()
    metrics, errors = Metrics(), LoggingErrorTracker()
    infrastructure = (
        Infrastructure(configuration, metrics) if configuration.infrastructure_enabled else None
    )
    infrastructure_probes = infrastructure.probes if infrastructure else ()
    recorder = AIRunRecorder(
        infrastructure.database
        if infrastructure and configuration.telemetry_persistence_enabled
        else None,
        metrics,
        errors,
        configuration.telemetry_buffer_capacity,
    )
    ai = AIProviders(configuration, recorder)
    speech = SpeechProviders(configuration, recorder)
    counter: RateCounter = (
        RedisRateCounter(infrastructure.redis)
        if infrastructure is not None and infrastructure.redis is not None
        else MemoryRateCounter()
    )
    security = RateGuard(counter, configuration.environment)
    readiness = CheckReadiness((application_probe, *infrastructure_probes, *probes))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        recorder.start()
        application_probe.start()
        logger.info("application.started")
        try:
            yield
        finally:
            application_probe.stop()
            await recorder.close()
            await ai.close()
            await speech.close()
            if infrastructure is not None:
                await infrastructure.close()
            logger.info("application.stopped")

    app = FastAPI(
        title=configuration.service_name,
        version="0.1.0",
        description=(
            "Pein API: identity, organizations, scenario publishing and deterministic simulations."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        SecurityLimitsMiddleware,
        guard=security,
        http_limit=configuration.rate_http_per_minute,
        socket_connect_limit=configuration.rate_socket_connects_per_minute,
        socket_message_limit=configuration.rate_socket_messages_per_minute,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(configuration.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH"],
        allow_headers=["Content-Type", "X-Request-ID", "Authorization"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(RequestContextMiddleware, metrics=metrics, errors=errors)
    app.add_middleware(SocketTelemetryMiddleware, metrics=metrics, errors=errors)
    app.include_router(build_health_router(readiness, configuration.service_name))
    install_error_handlers(app)
    sessions = SessionAccess(
        infrastructure.database if infrastructure else None,
        infrastructure.identity if infrastructure else None,
        ai.prospect,
        ai.timeout_seconds,
        configuration.llm_provider,
        ai.analyzer,
        ai.scenario_generator,
        security,
        configuration.rate_identity_per_minute,
    )
    authenticated = sessions.dependency()
    app.include_router(
        build_observability_router(
            authenticated, lambda: {**metrics.snapshot(), "ai_buffer": recorder.buffer()}
        )
    )
    app.state.telemetry = recorder
    app.state.metrics = metrics
    app.include_router(build_benchmark_router(authenticated))
    app.include_router(
        build_identity_router(
            authenticated,
            configuration.supabase_url,
            configuration.supabase_publishable_key,
        )
    )
    app.include_router(build_organization_router(authenticated))
    app.include_router(build_scenario_router(authenticated))
    app.include_router(build_generation_router(sessions))
    app.include_router(build_simulation_router(authenticated, sessions, configuration.cors_origins))
    app.include_router(build_evaluation_router(authenticated))
    app.include_router(build_report_router(authenticated))
    app.include_router(build_analytics_router(authenticated))
    app.include_router(build_team_analytics_router(authenticated))
    app.include_router(build_hiring_router(authenticated))
    app.include_router(build_learning_router(authenticated))
    voice = VoiceWorkflow(speech.stt, speech.tts)
    live_voice = (
        LiveVoice(
            sessions,
            voice,
            RedisVoiceSlot(infrastructure.redis),
            frozenset(configuration.realtime_voice_organizations),
            configuration.cors_origins,
            ai.voice_prospect,
        )
        if infrastructure is not None
        and infrastructure.redis is not None
        and configuration.realtime_voice_organizations
        and ai.voice_prospect is not None
        and configuration.stt_provider == configuration.tts_provider == "compatible"
        else None
    )
    app.include_router(
        build_voice_router(
            sessions,
            voice,
            configuration.cors_origins,
            configuration.stt_provider,
            configuration.tts_provider,
            live_voice,
        )
    )
    return app
