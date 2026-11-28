from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from app.evaluations.domain.models import EvaluationResult, SemanticEvaluation
from app.simulations.domain.models import SimulationReplay


class JobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class EvaluationJob:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    branch_id: UUID
    scenario_version_id: UUID
    final_revision: int
    rubric_version: int
    status: JobStatus
    attempts: int
    available_at: datetime
    created_at: datetime
    lease_token: UUID | None = None
    lease_until: datetime | None = None
    error_code: str | None = None
    result: EvaluationResult | None = None
    completed_at: datetime | None = None


class EvaluationRepository(Protocol):
    async def request(self, replay: SimulationReplay, now: datetime) -> EvaluationJob: ...
    async def find(self, organization_id: UUID, simulation_id: UUID) -> EvaluationJob | None: ...


class SemanticEvaluationPort(Protocol):
    async def evaluate(self, replay: SimulationReplay) -> SemanticEvaluation: ...


class EvaluationWorkRepository(Protocol):
    async def pending(self, now: datetime) -> tuple[UUID, ...]: ...
    async def claim(self, job_id: UUID, now: datetime) -> EvaluationJob | None: ...
    async def context(self, job: EvaluationJob) -> None: ...
    async def complete(
        self, job: EvaluationJob, result: EvaluationResult, now: datetime
    ) -> bool: ...
    async def fail(self, job: EvaluationJob, code: str, now: datetime) -> None: ...
