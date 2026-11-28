from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from pydantic import TypeAdapter
from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.evaluations.application.ports import EvaluationJob, JobStatus
from app.evaluations.domain.models import RUBRIC_VERSION, EvaluationResult
from app.evaluations.infrastructure.tables import evaluation_jobs
from app.shared.persistence.context import set_context
from app.simulations.domain.models import SimulationReplay

RESULT_ADAPTER = TypeAdapter(EvaluationResult)


def job_from_row(row: Mapping[Any, Any]) -> EvaluationJob:
    return EvaluationJob(
        row["id"],
        row["organization_id"],
        row["simulation_id"],
        row["branch_id"],
        row["scenario_version_id"],
        row["final_revision"],
        row["rubric_version"],
        JobStatus(row["status"]),
        row["attempts"],
        row["available_at"],
        row["created_at"],
        row["lease_token"],
        row["lease_until"],
        row["error_code"],
        RESULT_ADAPTER.validate_python(row["result"]) if row.get("result") is not None else None,
        row["completed_at"],
    )


class SqlEvaluationJobs:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def request(self, replay: SimulationReplay, now: datetime) -> EvaluationJob:
        simulation = replay.simulation
        await self._session.execute(
            insert(evaluation_jobs)
            .values(
                id=uuid4(),
                organization_id=simulation.organization_id,
                simulation_id=simulation.id,
                branch_id=simulation.active_branch_id,
                scenario_version_id=simulation.scenario_version_id,
                final_revision=simulation.revision,
                rubric_version=RUBRIC_VERSION,
                status=JobStatus.PENDING.value,
                attempts=0,
                available_at=now,
                created_at=now,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    "organization_id",
                    "simulation_id",
                    "branch_id",
                    "final_revision",
                    "rubric_version",
                ]
            )
        )
        job = await self.find(simulation.organization_id, simulation.id)
        assert job is not None
        return job

    async def find(self, organization_id: UUID, simulation_id: UUID) -> EvaluationJob | None:
        row = (
            (
                await self._session.execute(
                    select(evaluation_jobs)
                    .where(
                        evaluation_jobs.c.organization_id == organization_id,
                        evaluation_jobs.c.simulation_id == simulation_id,
                    )
                    .order_by(evaluation_jobs.c.created_at.desc())
                    .limit(1)
                )
            )
            .mappings()
            .one_or_none()
        )
        return job_from_row(row) if row else None

    async def pending(self, now: datetime) -> tuple[UUID, ...]:
        return tuple(
            (
                await self._session.scalars(
                    select(evaluation_jobs.c.id)
                    .where(
                        or_(
                            (evaluation_jobs.c.status == "PENDING")
                            & (evaluation_jobs.c.available_at <= now),
                            (evaluation_jobs.c.status == "RUNNING")
                            & (evaluation_jobs.c.lease_until <= now),
                        )
                    )
                    .order_by(evaluation_jobs.c.available_at)
                    .limit(200)
                )
            ).all()
        )

    async def claim(self, job_id: UUID, now: datetime) -> EvaluationJob | None:
        row = (
            (
                await self._session.execute(
                    select(*(column for column in evaluation_jobs.c if column.name != "result"))
                    .where(
                        evaluation_jobs.c.id == job_id,
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        job = job_from_row(row)
        if (
            job.status in {JobStatus.COMPLETED, JobStatus.FAILED}
            or (job.status is JobStatus.PENDING and job.available_at > now)
            or (job.status is JobStatus.RUNNING and job.lease_until and job.lease_until > now)
        ):
            return None
        if job.attempts >= 3:
            await self._session.execute(
                update(evaluation_jobs)
                .where(evaluation_jobs.c.id == job.id)
                .values(
                    status="FAILED",
                    lease_token=None,
                    lease_until=None,
                    error_code="ATTEMPTS_EXHAUSTED",
                )
            )
            return None
        result = await self._session.execute(
            update(evaluation_jobs)
            .where(evaluation_jobs.c.id == job.id)
            .values(
                status="RUNNING",
                attempts=job.attempts + 1,
                lease_token=uuid4(),
                lease_until=now + timedelta(seconds=90),
                error_code=None,
            )
            .returning(*(column for column in evaluation_jobs.c if column.name != "result"))
        )
        return job_from_row(result.mappings().one())

    async def context(self, job: EvaluationJob) -> None:
        await set_context(
            self._session,
            evaluation_job_id=str(job.id),
            evaluation_lease_token=str(job.lease_token),
        )

    async def complete(self, job: EvaluationJob, result: EvaluationResult, now: datetime) -> bool:
        row = await self._session.execute(
            update(evaluation_jobs)
            .where(
                *self._lease(job, now),
            )
            .values(
                status="COMPLETED",
                result=RESULT_ADAPTER.dump_python(result, mode="json"),
                completed_at=now,
                lease_token=None,
                lease_until=None,
            )
            .returning(evaluation_jobs.c.id)
        )
        return row.scalar_one_or_none() is not None

    async def fail(self, job: EvaluationJob, code: str, now: datetime) -> None:
        await self._session.execute(
            update(evaluation_jobs)
            .where(*self._lease(job, now))
            .values(
                status="FAILED" if job.attempts >= 3 or code == "SOURCE_CONFLICT" else "PENDING",
                available_at=now + timedelta(seconds=5 * 2**job.attempts),
                error_code=code,
                lease_token=None,
                lease_until=None,
            )
        )

    @staticmethod
    def _lease(job: EvaluationJob, now: datetime) -> tuple[Any, ...]:
        return (
            evaluation_jobs.c.id == job.id,
            evaluation_jobs.c.status == "RUNNING",
            evaluation_jobs.c.lease_token == job.lease_token,
            evaluation_jobs.c.lease_until > now,
        )
