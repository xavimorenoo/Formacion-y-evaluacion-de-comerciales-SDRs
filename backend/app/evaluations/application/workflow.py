"""Short transactions surround evaluation; no provider I/O holds a database transaction."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.ai.application.contracts import LLMFailure
from app.evaluations.application.ports import EvaluationWorkRepository, SemanticEvaluationPort
from app.evaluations.domain.scoring import evaluate, with_semantic
from app.scenarios.application.ports import ScenarioRepository
from app.shared.errors import Conflict
from app.shared.jobs.ports import JobQueuePort
from app.simulations.application.ports import SimulationRepository
from app.simulations.domain.lineage import effective_replay


@dataclass(frozen=True)
class EvaluationWorkSession:
    jobs: EvaluationWorkRepository
    simulations: SimulationRepository
    scenarios: ScenarioRepository


type WorkTransaction = Callable[[], AbstractAsyncContextManager[EvaluationWorkSession]]


@dataclass(frozen=True)
class EvaluationRun:
    status: str
    attempt: int = 0
    queue_wait_ms: int = 0


async def dispatch(transaction: WorkTransaction, queue: JobQueuePort, now: datetime) -> int:
    async with transaction() as session:
        identifiers = await session.jobs.pending(now)
    for identifier in identifiers:
        await queue.enqueue_evaluation(identifier)
    return len(identifiers)


async def run_evaluation(
    transaction: WorkTransaction,
    semantic: SemanticEvaluationPort,
    identifier: UUID,
    clock: Callable[[], datetime],
) -> EvaluationRun:
    async with transaction() as session:
        claimed_at = clock()
        job = await session.jobs.claim(identifier, claimed_at)
    if job is None:
        return EvaluationRun("skipped")
    wait = max(0, int((claimed_at - job.available_at).total_seconds() * 1000))
    try:
        async with transaction() as session:
            await session.jobs.context(job)
            replay = await session.simulations.replay(job.organization_id, job.simulation_id)
            version = await session.scenarios.get_version(
                job.organization_id, job.scenario_version_id
            )
        if (
            replay is None
            or version is None
            or (
                replay.simulation.active_branch_id != job.branch_id
                or replay.simulation.revision != job.final_revision
            )
        ):
            raise Conflict("La llamada no coincide con el trabajo.")
        result = evaluate(replay, version)
        async with asyncio.timeout(60):
            judgment = await semantic.evaluate(effective_replay(replay))
        result = with_semantic(result, judgment)
        async with transaction() as session:
            completed = await session.jobs.complete(job, result, clock())
        return EvaluationRun("completed" if completed else "stale", job.attempts, wait)
    except Exception as error:
        # Stable safe code only; provider text, transcript and secrets never become API errors.
        code = (
            error.code
            if isinstance(error, LLMFailure)
            else "SOURCE_CONFLICT"
            if isinstance(error, Conflict)
            else "EVALUATION_UNAVAILABLE"
        )
        async with transaction() as session:
            await session.jobs.fail(job, code, clock())
        terminal = job.attempts >= 3 or code == "SOURCE_CONFLICT"
        return EvaluationRun("failed" if terminal else "retry", job.attempts, wait)
