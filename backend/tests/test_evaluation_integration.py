import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from app.ai.application.contracts import LLMFailure, LLMRequest, LLMResult
from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.bootstrap.evaluation_work import work_transaction, worker_database
from app.bootstrap.settings import Settings
from app.coaching.domain.models import CoachAction, CoachMode
from app.evaluations.application.ports import EvaluationJob
from app.evaluations.application.semantic import SemanticEvaluator
from app.evaluations.application.workflow import run_evaluation
from app.evaluations.domain.scoring import evaluate, with_semantic
from app.evaluations.infrastructure.repository import SqlEvaluationJobs
from app.evaluations.infrastructure.tables import evaluation_jobs
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.scenarios.domain.models import utc_now
from app.shared.persistence.database import Database
from app.simulations.infrastructure.repository import SqlSimulations
from tests.local_identity import LocalIdentity, local_sql
from tests.test_coaching_integration import Practice
from tests.test_coaching_integration import practice as practice
from tests.test_simulation_integration import _set_actor
from tests.test_simulation_integration import identity as identity

pytestmark = pytest.mark.integration


@pytest.fixture
async def worker_db() -> AsyncIterator[Database]:
    database = worker_database(Settings())
    try:
        yield database
    finally:
        await database.close()


async def request_job(practice: Practice, identity: LocalIdentity) -> EvaluationJob:
    await practice.action(CoachAction.MODE, CoachMode.OFF)
    await practice.turn("next")
    end = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/end",
        headers=identity.headers(practice.token),
        json={"expected_revision": (await practice.replay()).simulation.revision},
    )
    assert end.status_code == 200, end.text
    url = f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/evaluation"
    # Schedule atomically beyond the live dispatcher's clock. Moving a job after
    # POST races the worker, which can already have completed the immutable result.
    with patch("app.evaluations.api.routes.utc_now", return_value=utc_now() + timedelta(hours=1)):
        response = await identity.api.post(url, headers=identity.headers(practice.token))
    assert response.status_code == 202, response.text
    job_id = UUID(response.json()["id"])
    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, practice.actor, practice.subject)
        await SqlSimulations(session).set_context(
            OrganizationContext(practice.actor, practice.tenant, frozenset(Permission))
        )
        job = await SqlEvaluationJobs(session).find(practice.tenant, practice.simulation_id)
        assert job is not None and job.id == job_id
        return job


async def test_worker_persists_one_result_and_duplicate_delivery_is_noop(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
) -> None:
    job = await request_job(practice, identity)
    now = utc_now() + timedelta(hours=1, seconds=1)
    provider = FakeStructuredLLMAdapter()
    await asyncio.gather(
        *(
            run_evaluation(
                lambda: work_transaction(worker_db),
                SemanticEvaluator(provider),
                job.id,
                lambda: now,
            )
            for _ in range(2)
        )
    )
    response = await identity.api.get(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/evaluation",
        headers=identity.headers(practice.token),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "COMPLETED" and body["attempts"] == 1
    assert body["result"]["semantic"]["status"] == "FAKE_NOT_ASSESSED"
    assert "lease_token" not in body and "lease_until" not in body
    assert body["result"]["branch_id"] == body["branch_id"]
    assert len(provider.requests) == 1
    repeated = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/evaluation",
        headers=identity.headers(practice.token),
    )
    assert repeated.json()["id"] == body["id"] and repeated.json()["result"] == body["result"]


async def test_live_lease_scopes_worker_and_expired_owner_cannot_complete(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
) -> None:
    job = await request_job(practice, identity)
    now = utc_now() + timedelta(hours=1, seconds=1)
    async with work_transaction(worker_db) as work:
        assert await work.simulations.replay(job.organization_id, job.simulation_id) is None
        claimed = await work.jobs.claim(job.id, now)
        assert claimed is not None
    async with work_transaction(worker_db) as work:
        await work.jobs.context(claimed)
        replay = await work.simulations.replay(job.organization_id, job.simulation_id)
        sealed = await work.scenarios.get_version(job.organization_id, job.scenario_version_id)
        assert replay is not None and sealed is not None
        assert await work.simulations.replay(uuid4(), job.simulation_id) is None
        assert await work.scenarios.get_version(job.organization_id, uuid4()) is None
        result = with_semantic(
            evaluate(replay, sealed),
            await SemanticEvaluator(FakeStructuredLLMAdapter()).evaluate(replay),
        )
    later = now + timedelta(seconds=91)
    async with work_transaction(worker_db) as work:
        next_owner = await work.jobs.claim(job.id, later)
        assert next_owner is not None and next_owner.lease_token != claimed.lease_token
    async with work_transaction(worker_db) as work:
        assert not await work.jobs.complete(claimed, result, later)
        assert await work.jobs.complete(next_owner, result, later)


async def test_worker_has_no_business_writes_auth_access_or_global_result_reads(
    worker_db: Database,
) -> None:
    async with worker_db.sessions() as session:
        role = (
            await session.execute(
                text(
                    "SELECT current_user, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
        ).one()
        assert role == ("pein_worker", False, False, False, False)
        for query in (
            "SELECT result FROM pein.evaluation_jobs",
            "SELECT 1 FROM auth.sessions",
            "UPDATE pein.simulations SET revision = revision + 1",
            "DELETE FROM pein.evaluation_jobs",
        ):
            with pytest.raises(ProgrammingError):
                async with session.begin_nested():
                    await session.execute(text(query))
        assert (await session.execute(select(evaluation_jobs.c.id))).all() is not None


async def test_crashed_worker_exhaustion_and_expired_context_cannot_read(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
) -> None:
    job = await request_job(practice, identity)
    clock = utc_now() + timedelta(hours=1, seconds=1)
    claimed = None
    for _ in range(3):
        async with work_transaction(worker_db) as work:
            claimed = await work.jobs.claim(job.id, clock)
            assert claimed is not None
            assert await work.jobs.claim(job.id, clock) is None
        clock += timedelta(seconds=91)
    assert claimed is not None
    local_sql(
        "UPDATE pein.evaluation_jobs SET lease_until = now() - interval '1 second' "
        f"WHERE id = '{job.id}';"
    )
    async with work_transaction(worker_db) as work:
        await work.jobs.context(claimed)
        assert await work.simulations.replay(job.organization_id, job.simulation_id) is None
        assert await work.jobs.claim(job.id, clock) is None
    response = await identity.api.get(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/evaluation",
        headers=identity.headers(practice.token),
    )
    assert response.json()["status"] == "FAILED"
    assert response.json()["error_code"] == "ATTEMPTS_EXHAUSTED"


async def test_evaluation_permissions_and_open_call_guard(
    practice: Practice, identity: LocalIdentity
) -> None:
    url = f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/evaluation"
    response = await identity.api.post(url, headers=identity.headers(practice.token))
    assert response.status_code == 409
    await practice.turn("pitch")
    assert (
        await identity.api.post(url, headers=identity.headers(practice.token))
    ).status_code == 409
    foreign_token, _ = await identity.account()
    for method in (identity.api.get, identity.api.post):
        assert (await method(url, headers=identity.headers(foreign_token))).status_code in {
            403,
            404,
        }
    assert (await identity.api.get(url)).status_code == 401
    for role in ("SDR", "Candidate"):
        other_token, profile = await identity.account()
        added = await identity.api.post(
            f"/v1/organizations/{practice.tenant}/members",
            headers=identity.headers(practice.token),
            json={"user_id": profile["id"], "roles": [role]},
        )
        assert added.status_code == 201
        for method in (identity.api.get, identity.api.post):
            assert (await method(url, headers=identity.headers(other_token))).status_code in {
                403,
                404,
            }


async def test_failures_retry_durably_then_stop_without_false_result(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
) -> None:
    job = await request_job(practice, identity)
    now = utc_now() + timedelta(hours=1, seconds=1)

    class FailingProvider(FakeStructuredLLMAdapter):
        async def complete(self, request: LLMRequest) -> LLMResult:
            raise LLMFailure("invalid_evaluation_evidence")

    for _ in range(3):

        def clock(moment: datetime = now) -> datetime:
            return moment

        await run_evaluation(
            lambda: work_transaction(worker_db),
            SemanticEvaluator(FailingProvider()),
            job.id,
            clock,
        )
        now += timedelta(seconds=60)
    response = await identity.api.get(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/evaluation",
        headers=identity.headers(practice.token),
    )
    assert response.json()["status"] == "FAILED" and response.json()["attempts"] == 3
    assert response.json()["error_code"] == "invalid_evaluation_evidence"
    assert response.json()["result"] is None


async def test_redis_dispatcher_delivers_real_worker_and_keeps_completed_result(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    job = await request_job(practice, identity)
    local_sql(f"UPDATE pein.evaluation_jobs SET available_at = now() WHERE id = '{job.id}';")
    url = f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/evaluation"
    for _ in range(20):
        response = await identity.api.get(url, headers=identity.headers(practice.token))
        body = response.json()
        if body["status"] == "COMPLETED":
            break
        assert body["status"] != "FAILED", body
        await asyncio.sleep(2)
    else:
        pytest.fail("The local Redis/Dramatiq worker did not finish evaluation")
    assert body["attempts"] == 1 and body["result"]["semantic"]["status"] == "FAKE_NOT_ASSESSED"
    repeat = await identity.api.post(url, headers=identity.headers(practice.token))
    assert repeat.json() == body
