"""Application boundaries for deterministic simulations."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.organizations.domain.models import OrganizationContext
from app.scenarios.domain.models import ScenarioVersion
from app.simulations.domain.models import (
    AnalysisContext,
    ProspectContext,
    ProspectPlan,
    Simulation,
    SimulationEnd,
    SimulationReplay,
    SimulationStart,
    SimulationStep,
    StoredCommand,
    TurnLease,
    TurnObservation,
    TurnReceipt,
)


class TurnAttachmentPort(Protocol):
    async def validate(
        self,
        organization: UUID,
        simulation: UUID,
        capture: UUID,
        command: UUID,
        revision: int,
        *,
        already_confirmed: bool = False,
    ) -> None: ...
    async def attach(
        self, organization: UUID, simulation: UUID, capture: UUID, command: UUID
    ) -> None: ...


class ConversationAnalyzer(Protocol):
    async def analyze(
        self, text: str, context: AnalysisContext | None = None
    ) -> TurnObservation: ...


class AssessmentAccess(Protocol):
    async def authorize_simulation(
        self, actor: UUID, organization: UUID, simulation: UUID, now: datetime
    ) -> OrganizationContext: ...


class ProspectAgent(Protocol):
    async def respond(self, context: ProspectContext) -> ProspectPlan: ...


class CoachPolicyPort(Protocol):
    def __call__(
        self,
        step: SimulationStep,
        observation: TurnObservation,
        before: Simulation,
        now: datetime,
        version: ScenarioVersion,
    ) -> SimulationStep: ...


class SimulationRepository(Protocol):
    async def set_context(self, context: OrganizationContext) -> None: ...
    async def add_start(self, start: SimulationStart) -> None: ...
    async def get(
        self, organization_id: UUID, simulation_id: UUID, *, for_update: bool = False
    ) -> Simulation | None: ...
    async def get_command(
        self, organization_id: UUID, simulation_id: UUID, client_command_id: UUID
    ) -> StoredCommand | None: ...
    async def save_step(
        self,
        step: SimulationStep,
        client_command_id: UUID,
        input_hash: str,
        expected_revision: int,
        sdr_text: str,
        receipt: TurnReceipt,
        completed_at: datetime,
    ) -> None: ...
    async def save_end(self, ending: SimulationEnd, expected_revision: int) -> None: ...
    async def get_lease(self, organization_id: UUID, simulation_id: UUID) -> TurnLease | None: ...
    async def reserve_turn(self, lease: TurnLease) -> None: ...
    async def release_turn(self, lease: TurnLease, now: datetime) -> None: ...
    async def replay(
        self, organization_id: UUID, simulation_id: UUID
    ) -> SimulationReplay | None: ...
