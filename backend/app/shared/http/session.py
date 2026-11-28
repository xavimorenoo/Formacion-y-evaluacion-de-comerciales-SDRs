"""Request services expose application contracts, never SQL sessions to controllers."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID

from app.analytics.application.benchmarks import BenchmarkReader
from app.analytics.application.ports import ParticipantAnalytics
from app.analytics.application.team_ports import (
    AssignmentRepository,
    TeamAnalytics,
    TeamReportReader,
)
from app.coaching.application.ports import CoachingRepository
from app.evaluations.application.ports import EvaluationRepository
from app.hiring.application.ports import HiringRepository
from app.identity.application.platform import PlatformAccess
from app.identity.application.ports import UserRepository
from app.identity.domain.models import User, VerifiedIdentity
from app.learning.application.ports import LearningRepository, LearningSource
from app.observability.application.history import AIHistory
from app.organizations.application.ports import OrganizationRepository
from app.scenarios.application.ports import ScenarioRepository
from app.simulations.application.ports import (
    AssessmentAccess,
    CoachPolicyPort,
    ConversationAnalyzer,
    ProspectAgent,
    SimulationRepository,
)
from app.voice.application.ports import VoiceRepository


@dataclass(frozen=True)
class RequestServices:
    user: User
    users: UserRepository
    organizations: OrganizationRepository
    platform: PlatformAccess
    scenarios: ScenarioRepository
    simulations: SimulationRepository
    analyzer: ConversationAnalyzer
    prospect: ProspectAgent
    provider_mode: Literal["fake", "compatible"] = "fake"
    coaching: CoachingRepository | None = None
    coach_policy: CoachPolicyPort | None = None
    evaluations: EvaluationRepository | None = None
    analytics: ParticipantAnalytics | None = None
    team_analytics: TeamAnalytics | None = None
    assignments: AssignmentRepository | None = None
    team_reports: TeamReportReader | None = None
    hiring: HiringRepository | None = None
    assessment_access: AssessmentAccess | None = None
    voice: VoiceRepository | None = None
    learning: LearningRepository | None = None
    learning_source: LearningSource | None = None
    benchmarks: BenchmarkReader | None = None
    ai_history: AIHistory | None = None


SessionDependency = Callable[..., AsyncIterator[RequestServices]]


class RealtimeSessionAccess(Protocol):
    async def verify(self, token: str) -> VerifiedIdentity: ...
    def services(
        self, identity: VerifiedIdentity
    ) -> AbstractAsyncContextManager[RequestServices]: ...
    async def take_turn(
        self,
        identity: VerifiedIdentity,
        organization_id: UUID,
        simulation_id: UUID,
        command_id: UUID,
        expected_revision: int,
        text: str,
        voice_capture_id: UUID | None = None,
    ) -> None: ...
