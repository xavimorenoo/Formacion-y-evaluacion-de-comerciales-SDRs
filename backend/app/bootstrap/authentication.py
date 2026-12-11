"""Composition of bearer verification and short authenticated transactions."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.analytics.infrastructure.assignment_repository import SqlAssignments
from app.analytics.infrastructure.benchmarks import SqlBenchmarks
from app.analytics.infrastructure.repository import SqlParticipantAnalytics
from app.analytics.infrastructure.team_reports import SqlTeamReportReader
from app.analytics.infrastructure.team_repository import SqlTeamAnalytics
from app.coaching.domain.engine import intervene
from app.evaluations.infrastructure.repository import SqlEvaluationJobs
from app.hiring.application.service import HiringService
from app.hiring.infrastructure.repository import SqlHiring
from app.identity.application.ports import IdentityProvider
from app.identity.domain.models import VerifiedIdentity
from app.identity.infrastructure.platform import SqlPlatformAccess
from app.identity.infrastructure.users import SqlUsers
from app.learning.infrastructure.repository import SqlLearning
from app.learning.infrastructure.source import SqlLearningSource
from app.observability.infrastructure.history import SqlAIHistory
from app.organizations.infrastructure.repository import SqlOrganizations
from app.scenarios.application.builder import ScenarioBuilderDetail
from app.scenarios.application.generation import (
    GenerationBrief,
    GenerationSession,
    ScenarioGenerationPort,
    ScenarioGenerationWorkflow,
)
from app.scenarios.domain.models import ScenarioVersion, utc_now
from app.scenarios.infrastructure.repository import SqlScenarios
from app.shared.errors import AuthenticationRequired, DependencyUnavailable
from app.shared.http.session import RequestServices, SessionDependency
from app.shared.persistence.database import Database
from app.shared.security.rate_limits import RateGuard
from app.simulations.application.conversation_analyzer import HybridConversationAnalyzer
from app.simulations.application.live_prospect import PreparedVoiceProspect
from app.simulations.application.ports import ConversationAnalyzer, ProspectAgent
from app.simulations.application.service import (
    ConfirmedVoiceContext,
    LiveVoiceHandoff,
    PreparedTurn,
    SimulationExperience,
    SimulationRunner,
)
from app.simulations.application.turn_workflow import (
    SimulationTurnWorkflow,
    TurnSession,
)
from app.simulations.domain.models import SimulationReplay
from app.simulations.infrastructure.fake_llm import FakeLLMAdapter
from app.simulations.infrastructure.repository import SqlSimulations
from app.voice.application.workflow import VoiceSession, VoiceWorkflow
from app.voice.domain.models import AudioCapture, VoiceSegment
from app.voice.infrastructure.access import RunnerVoiceAccess, VoiceTurnAttachment
from app.voice.infrastructure.repository import SqlVoiceSegments


class SessionAccess:
    """Authenticates transports and creates one database transaction per operation."""

    def __init__(
        self,
        database: Database | None,
        identity_provider: IdentityProvider | None,
        prospect: ProspectAgent | None = None,
        timeout_seconds: float = 15,
        provider_mode: Literal["fake", "compatible"] = "fake",
        analyzer: ConversationAnalyzer | None = None,
        scenario_generator: ScenarioGenerationPort | None = None,
        security: RateGuard | None = None,
        identity_limit: int = 300,
    ) -> None:
        self._database = database
        self._security, self._identity_limit = security, identity_limit
        self._identity_provider = identity_provider
        self._prospect = prospect or FakeLLMAdapter()
        self._analyzer = analyzer or HybridConversationAnalyzer()
        self._workflow = SimulationTurnWorkflow(self._prospect, timeout_seconds, self._analyzer)
        self._provider_mode = provider_mode
        self._generation = (
            ScenarioGenerationWorkflow(scenario_generator) if scenario_generator else None
        )

    async def verify(self, token: str) -> VerifiedIdentity:
        if not token:
            raise AuthenticationRequired("Inicia sesión para continuar.")
        if self._database is None or self._identity_provider is None:
            raise DependencyUnavailable("El acceso todavía no está configurado.")
        return await self._identity_provider.verify(token)

    @asynccontextmanager
    async def services(self, identity: VerifiedIdentity) -> AsyncIterator[RequestServices]:
        if identity.expires_at <= utc_now():
            raise AuthenticationRequired("La sesión ha caducado. Vuelve a entrar.")
        if self._security is not None:
            await self._security.check("identity", str(identity.subject), self._identity_limit)
        if self._database is None:
            raise DependencyUnavailable("El acceso todavía no está configurado.")
        async with self._database.sessions() as session, session.begin():
            users = SqlUsers(session)
            user = await users.resolve(identity)
            hiring = SqlHiring(session)
            organizations = SqlOrganizations(session)
            scenarios = SqlScenarios(session)
            simulations = SqlSimulations(session)
            yield RequestServices(
                user,
                users,
                SqlOrganizations(session),
                SqlPlatformAccess(session),
                SqlScenarios(session),
                SqlSimulations(session),
                self._analyzer,
                self._prospect,
                self._provider_mode,
                SqlSimulations(session),
                coach_policy=intervene,
                evaluations=SqlEvaluationJobs(session),
                analytics=SqlParticipantAnalytics(session),
                team_analytics=SqlTeamAnalytics(session),
                assignments=SqlAssignments(session),
                team_reports=SqlTeamReportReader(session),
                hiring=hiring,
                assessment_access=HiringService(hiring, organizations, scenarios, simulations),
                voice=SqlVoiceSegments(session),
                learning=SqlLearning(session),
                learning_source=SqlLearningSource(session),
                benchmarks=SqlBenchmarks(session),
                ai_history=SqlAIHistory(session),
            )

    @asynccontextmanager
    async def _turn_transaction(
        self, identity: VerifiedIdentity, *, regular_practice: bool = False
    ) -> AsyncIterator[TurnSession]:
        async with self.services(identity) as services:
            yield self._turn_session(services, regular_practice=regular_practice)

    def _turn_session(self, services: RequestServices, *, regular_practice: bool) -> TurnSession:
        runner = SimulationRunner(
            services.simulations,
            services.scenarios,
            services.organizations,
            services.analyzer,
            services.prospect,
            provider_mode=self._provider_mode,
            coach_policy=services.coach_policy,
            assessment_access=None if regular_practice else services.assessment_access,
        )
        return TurnSession(
            services.user.id,
            runner,
            VoiceTurnAttachment(services.voice, runner, services.user.id)
            if services.voice
            else None,
        )

    @asynccontextmanager
    async def voice_session(
        self, token: str, *, regular_practice: bool = False
    ) -> AsyncIterator[VoiceSession]:
        # Verify JWT/session again on both sides of each speech provider call.
        identity = await self.verify(token)
        async with self.services(identity) as services:
            assert services.voice is not None
            turns = self._turn_session(services, regular_practice=regular_practice)
            yield VoiceSession(
                turns.actor,
                RunnerVoiceAccess(turns.runner),
                services.voice,
                services.organizations,
                turns,
            )

    async def take_turn(
        self,
        identity: VerifiedIdentity,
        organization_id: UUID,
        simulation_id: UUID,
        command_id: UUID,
        expected_revision: int,
        text: str,
        voice_capture_id: UUID | None = None,
    ) -> None:
        await self._workflow.take_turn(
            lambda: self._turn_transaction(identity),
            organization_id,
            simulation_id,
            command_id,
            expected_revision,
            text,
            utc_now,
            voice_capture_id,
        )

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
    ) -> None:
        confirmed_voice = ConfirmedVoiceContext(confirmed_replay, prospect.version)

        @asynccontextmanager
        async def transaction() -> AsyncIterator[TurnSession]:
            identity = await self.verify(token)
            async with self._turn_transaction(identity, regular_practice=True) as session:
                yield session

        async def prepare(
            session: VoiceSession, captured: VoiceSegment, handoff: LiveVoiceHandoff
        ) -> PreparedTurn:
            assert session.turns is not None
            return await self._workflow.prepare_live_turn(
                session.turns,
                handoff,
                command_id,
                expected_revision,
                captured.text,
                utc_now,
                confirmed_voice,
            )

        captured, prepared = await speech.capture_live(
            lambda: self.voice_session(token, regular_practice=True),
            organization_id,
            simulation_id,
            expected_revision,
            audio,
            utc_now,
            prepare,
            confirmed_voice,
        )
        await self._workflow.resolve_turn(
            transaction,
            prepared,
            captured.text,
            utc_now,
            captured.id,
            deliver=lambda text: deliver(captured.branch_id, text),
            live_prospect=prospect,
            on_prepared=on_prepared,
        )

    async def live_voice_version(
        self, token: str, organization_id: UUID, simulation_id: UUID
    ) -> ScenarioVersion:
        identity = await self.verify(token)
        async with self._turn_transaction(identity, regular_practice=True) as session:
            return await session.runner.live_voice_version(
                session.actor, organization_id, simulation_id
            )

    async def end_live_voice(
        self, token: str, organization_id: UUID, simulation_id: UUID, expected_revision: int
    ) -> SimulationExperience:
        identity = await self.verify(token)
        async with self._turn_transaction(identity, regular_practice=True) as session:
            await session.runner.end(
                session.actor, organization_id, simulation_id, expected_revision, utc_now()
            )
            return await session.runner.experience(session.actor, organization_id, simulation_id)

    def dependency(self) -> SessionDependency:
        bearer = HTTPBearer(auto_error=False)

        async def authenticated(
            credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
        ) -> AsyncIterator[RequestServices]:
            if credentials is None:
                raise AuthenticationRequired("Inicia sesión para continuar.")
            identity = await self.verify(credentials.credentials)
            async with self.services(identity) as services:
                yield services

        return authenticated

    async def generate_scenario(
        self, identity: VerifiedIdentity, organization: UUID, brief: GenerationBrief
    ) -> ScenarioBuilderDetail:
        if self._generation is None:
            raise DependencyUnavailable("La generación todavía no está configurada.")

        @asynccontextmanager
        async def transaction() -> AsyncIterator[GenerationSession]:
            async with self.services(identity) as services:
                yield GenerationSession(
                    services.user.id, services.organizations, services.scenarios
                )

        return await self._generation.generate(transaction, organization, brief, utc_now)


def build_session_dependency(
    database: Database | None,
    identity_provider: IdentityProvider | None,
) -> SessionDependency:
    return SessionAccess(database, identity_provider).dependency()
