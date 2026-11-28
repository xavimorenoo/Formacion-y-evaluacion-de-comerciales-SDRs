from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import pytest

from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.bootstrap.evaluation_work import work_transaction
from app.coaching.domain.models import CoachAction, CoachMode
from app.evaluations.application.ports import EvaluationJob
from app.evaluations.application.semantic import SemanticEvaluator
from app.evaluations.application.workflow import run_evaluation
from app.evaluations.infrastructure.repository import SqlEvaluationJobs
from app.scenarios.domain.models import utc_now
from app.shared.persistence.database import Database
from tests.local_identity import LocalIdentity
from tests.test_coaching_integration import Practice
from tests.test_coaching_integration import practice as practice
from tests.test_evaluation_integration import request_job
from tests.test_evaluation_integration import worker_db as worker_db
from tests.test_simulation_integration import identity as identity

pytestmark = pytest.mark.integration


async def test_report_closed_only_and_own_participant_even_after_evaluation(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
) -> None:
    url = f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/report"
    headers = identity.headers(practice.token)
    assert (await identity.api.get(url, headers=headers)).status_code == 409
    await practice.turn("pitch")
    assert (await identity.api.get(url, headers=headers)).status_code == 409
    job = await request_job(practice, identity)
    pending = await identity.api.get(url, headers=headers)
    assert pending.status_code == 200, pending.text
    assert pending.headers["cache-control"] == "no-store"
    assert pending.json()["evaluation"]["status"] == "PENDING"
    await run_evaluation(
        lambda: work_transaction(worker_db),
        SemanticEvaluator(FakeStructuredLLMAdapter()),
        job.id,
        lambda: utc_now() + timedelta(hours=1, seconds=1),
    )
    complete = await identity.api.get(url, headers=headers)
    assert complete.status_code == 200, complete.text
    report = complete.json()
    assert report["evaluation"]["status"] == "COMPLETED"
    assert report["evaluation"]["result"]["semantic"]["status"] == "FAKE_NOT_ASSESSED"
    assert report["coach"] and len(report["turns"]) == 4
    assert report["state_points"][0]["turn_id"] is None
    ids = {item["id"] for item in report["turns"]}
    assert all(item["turn_id"] in ids for item in report["timeline"] if item["turn_id"])
    assert not {"snapshots", "state", "branches", "lease_token"} & report.keys()
    for private in ("lease_token", "eligible_fact_keys", "unlock_condition", "snapshot_id"):
        assert private not in complete.text
    assert (await identity.api.get(url)).status_code == 401
    outsider, _ = await identity.account()
    assert (await identity.api.get(url, headers=identity.headers(outsider))).status_code in {
        403,
        404,
    }
    for role in ("SDR", "Candidate", "SalesManager", "Coach", "OrganizationAdmin"):
        token, profile = await identity.account()
        added = await identity.api.post(
            f"/v1/organizations/{practice.tenant}/members",
            headers=headers,
            json={"user_id": profile["id"], "roles": [role]},
        )
        assert added.status_code == 201
        assert (await identity.api.get(url, headers=identity.headers(token))).status_code in {
            403,
            404,
        }
    foreign_url = url.replace(str(practice.tenant), str(UUID(int=1)))
    assert (await identity.api.get(foreign_url, headers=headers)).status_code in {403, 404}
    # Another administrator revokes the participant after a successful report read.
    participant = (await practice.replay()).simulation.participant_membership_id
    revoked = await identity.api.patch(
        f"/v1/organizations/{practice.tenant}/members/{participant}",
        headers=identity.headers(token),
        json={"roles": ["OrganizationAdmin"], "active": False},
    )
    assert revoked.status_code == 200, revoked.text
    assert (await identity.api.get(url, headers=headers)).status_code in {403, 404}


async def test_report_rewind_projection_and_no_evaluation_yet(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    await practice.turn("prefix")
    await practice.turn("error")
    discarded = (await practice.replay()).turns[-2:]
    await practice.action(CoachAction.REWIND)
    await practice.turn("next")
    await practice.action(CoachAction.MODE, CoachMode.OFF)
    end = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/end",
        headers=identity.headers(practice.token),
        json={"expected_revision": (await practice.replay()).simulation.revision},
    )
    assert end.status_code == 200
    response = await identity.api.get(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/report",
        headers=identity.headers(practice.token),
    )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["evaluation"] is None
    assert report["discarded_turn_count"] == 2 and report["discarded_coach_count"] == 1
    assert report["coach"] == []
    assert {item["id"] for item in report["turns"]}.isdisjoint(str(item.id) for item in discarded)
    assert all(
        item["turn_id"] not in {str(turn.id) for turn in discarded}
        for item in report["state_points"]
    )


async def test_report_rejects_mismatched_evaluation_sources(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job = await request_job(practice, identity)
    await run_evaluation(
        lambda: work_transaction(worker_db),
        SemanticEvaluator(FakeStructuredLLMAdapter()),
        job.id,
        lambda: utc_now() + timedelta(hours=1, seconds=1),
    )
    original = SqlEvaluationJobs.find
    url = f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/report"
    for mismatch in ("branch", "revision", "content", "simulation"):

        async def inconsistent(
            self: SqlEvaluationJobs,
            organization_id: UUID,
            simulation_id: UUID,
            selected_mismatch: str = mismatch,
        ) -> EvaluationJob | None:
            actual = await original(self, organization_id, simulation_id)
            assert actual is not None and actual.result is not None
            if selected_mismatch == "branch":
                return replace(actual, branch_id=uuid4())
            if selected_mismatch == "revision":
                return replace(actual, final_revision=actual.final_revision + 1)
            if selected_mismatch == "content":
                return replace(actual, result=replace(actual.result, scenario_content_hash="wrong"))
            return replace(actual, result=replace(actual.result, simulation_id=uuid4()))

        with monkeypatch.context() as patch:
            patch.setattr(SqlEvaluationJobs, "find", inconsistent)
            response = await identity.api.get(url, headers=identity.headers(practice.token))
            assert response.status_code == 409, response.text
            assert "turns" not in response.json()
