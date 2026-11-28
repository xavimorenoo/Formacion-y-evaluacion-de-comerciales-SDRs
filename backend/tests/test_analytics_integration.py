from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import pytest

from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.analytics.infrastructure import read_models as analytics_repository
from app.bootstrap.assign_local import assign
from app.bootstrap.evaluation_work import work_transaction
from app.evaluations.application.semantic import SemanticEvaluator
from app.evaluations.application.workflow import run_evaluation
from app.evaluations.domain.models import EvaluationResult
from app.evaluations.infrastructure.repository import RESULT_ADAPTER
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.scenarios.domain.models import utc_now
from app.scenarios.infrastructure.repository import SqlScenarios
from app.shared.persistence.database import Database
from tests.local_identity import LocalIdentity, local_sql
from tests.test_coaching_integration import Practice
from tests.test_coaching_integration import practice as practice
from tests.test_evaluation_integration import request_job
from tests.test_evaluation_integration import worker_db as worker_db
from tests.test_scenario_domain import version
from tests.test_simulation_integration import _set_actor
from tests.test_simulation_integration import identity as identity

pytestmark = pytest.mark.integration


async def test_dashboard_pending_completed_isolation_revocation_and_filter_validation(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = f"/v1/organizations/{practice.tenant}/analytics/me"
    headers = identity.headers(practice.token)
    active = await identity.api.get(url, headers=headers)
    assert active.status_code == 200, active.text
    assert active.headers["cache-control"] == "no-store"
    assert active.json()["total_attempts"] == 1 and active.json()["series"] == []
    assert active.json()["history"][0]["overall"] is None
    job = await request_job(practice, identity)
    pending = (await identity.api.get(url, headers=headers)).json()
    assert pending["history"][0]["evaluation_status"] == "PENDING" and not pending["series"]
    await run_evaluation(
        lambda: work_transaction(worker_db),
        SemanticEvaluator(FakeStructuredLLMAdapter()),
        job.id,
        lambda: utc_now() + timedelta(hours=1, seconds=1),
    )
    evaluated = await identity.api.get(url, headers=headers)
    assert evaluated.status_code == 200, evaluated.text
    data = evaluated.json()
    assert data["history"][0]["overall"] is not None
    assert data["series"][0]["assisted"] is True  # Fixture started with Coach ON.
    assert data["series"][0]["semantic_status"] == "FAKE_NOT_ASSESSED"
    assert data["series"][0]["weaknesses"] == []
    adapter = RESULT_ADAPTER

    class ChangedResult:
        def validate_python(self, value: object) -> EvaluationResult:
            return replace(adapter.validate_python(value), branch_id=uuid4())

    with monkeypatch.context() as patch:
        patch.setattr(analytics_repository, "RESULT_ADAPTER", ChangedResult())
        incompatible = (await identity.api.get(url, headers=headers)).json()
        assert incompatible["history"][0]["evaluation_status"] == "INVALID"
        assert incompatible["history"][0]["overall"] is None and incompatible["series"] == []
    for private in (
        "transcript",
        "pain_hypothesis",
        "persona_snapshot",
        "lease_token",
        "source_hash",
    ):
        assert private not in evaluated.text
    assert (await identity.api.get(url)).status_code == 401
    assert (
        await identity.api.get(url, headers=headers, params={"assistance": "UNASSISTED"})
    ).json()["total_attempts"] == 0
    assert (
        await identity.api.get(url, headers=headers, params={"scenario_id": str(uuid4())})
    ).json()["total_attempts"] == 0
    for query in (
        {"since": "2025-01-01T00:00:00Z", "until": "2026-10-09T00:00:00Z"},
        {"since": "2026-10-09T00:00:00", "until": "2026-10-10T00:00:00Z"},
        {"since": "2026-10-10T00:00:00Z", "until": "2026-10-09T00:00:00Z"},
    ):
        assert (await identity.api.get(url, headers=headers, params=query)).status_code == 422
    assert (await identity.api.get(url, headers=headers, params={"page": 0})).status_code == 422
    assert (
        await identity.api.get(url.replace(str(practice.tenant), str(uuid4())), headers=headers)
    ).status_code in {403, 404}
    for role in ("SDR", "SalesManager", "Coach", "OrganizationAdmin", "Candidate"):
        token, profile = await identity.account()
        added = await identity.api.post(
            f"/v1/organizations/{practice.tenant}/members",
            headers=headers,
            json={"user_id": profile["id"], "roles": [role]},
        )
        assert added.status_code == 201, added.text
        response = await identity.api.get(url, headers=identity.headers(token))
        if role == "Candidate":
            assert response.status_code == 403
        else:
            assert response.status_code == 200 and response.json()["total_attempts"] == 0
            assert response.json()["scenarios"] == []
        if role == "OrganizationAdmin":
            admin_token = token
    participant = (await practice.replay()).simulation.participant_membership_id
    revoked = await identity.api.patch(
        f"/v1/organizations/{practice.tenant}/members/{participant}",
        headers=identity.headers(admin_token),
        json={"roles": ["OrganizationAdmin"], "active": False},
    )
    assert revoked.status_code == 200
    assert (await identity.api.get(url, headers=headers)).status_code in {403, 404}


async def test_own_assignments_are_persisted_idempotent_read_only_and_completed_after_assignment(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    current = (await practice.replay()).simulation
    participant = current.participant_membership_id
    version_id = current.scenario_version_id
    assignment = await assign(practice.tenant, participant, version_id, participant)
    assert await assign(practice.tenant, participant, version_id, participant) == assignment
    url = f"/v1/organizations/{practice.tenant}/analytics/me"
    headers = identity.headers(practice.token)
    data = (await identity.api.get(url, headers=headers)).json()
    assert len(data["assignments"]) == 1
    assert data["assignments"][0]["scenario_version_id"] == str(version_id)
    assert data["assignments"][0]["completed_attempts"] == 0
    # Only calls started after assignment count, even if an earlier call ends later.
    await request_job(practice, identity)
    assert (await identity.api.get(url, headers=headers)).json()["assignments"][0][
        "completed_attempts"
    ] == 0
    local_sql(
        f"UPDATE pein.scenario_assignments SET assigned_at = '{practice.clock.isoformat()}'"
        f"::timestamptz - interval '1 day' WHERE id = '{assignment}'"
    )
    assert (await identity.api.get(url, headers=headers)).json()["assignments"][0][
        "completed_attempts"
    ] == 1
    other_token, other_profile = await identity.account()
    response = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/members",
        headers=headers,
        json={"user_id": other_profile["id"], "roles": ["SDR"]},
    )
    assert response.status_code == 201
    assert (await identity.api.get(url, headers=identity.headers(other_token))).json()[
        "assignments"
    ] == []
    assert (
        local_sql(
            "SELECT has_table_privilege('pein_runtime', 'pein.scenario_assignments', 'INSERT'), "
            "has_table_privilege('anon', 'pein.scenario_assignments', 'SELECT'), "
            "has_table_privilege('authenticated', 'pein.scenario_assignments', 'SELECT'), "
            "has_table_privilege('service_role', 'pein.scenario_assignments', 'SELECT')"
        )
        == "t|f|f|f"
    )
    local_sql(
        f"UPDATE pein.scenario_assignments SET cancelled_at = now() WHERE id = '{assignment}'"
    )
    assert (await identity.api.get(url, headers=headers)).json()["assignments"] == []


async def test_history_pagination_is_complete_stable_and_does_not_request_jobs(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    headers = identity.headers(practice.token)
    version_id = (await practice.replay()).simulation.scenario_version_id
    base = f"/v1/organizations/{practice.tenant}"
    for _ in range(20):
        start = await identity.api.post(
            base + "/simulations",
            headers=headers,
            json={"scenario_version_id": str(version_id), "pain_hypothesis": "Hipótesis"},
        )
        assert start.status_code == 201, start.text
    page1 = (await identity.api.get(base + "/analytics/me", headers=headers)).json()
    page2 = (
        await identity.api.get(base + "/analytics/me", headers=headers, params={"page": 2})
    ).json()
    assert page1["total_attempts"] == page2["total_attempts"] == 21
    assert len(page1["history"]) == 20 and len(page2["history"]) == 1
    assert set(item["simulation_id"] for item in page1["history"]).isdisjoint(
        item["simulation_id"] for item in page2["history"]
    )
    assert page1["series"] == [] and page1["sample_truncated"] is False
    assert (
        local_sql(
            f"SELECT count(*) FROM pein.evaluation_jobs WHERE organization_id = '{practice.tenant}'"
        )
        == "0"
    )


async def test_briefing_can_pin_sealed_version_and_rejects_foreign_or_unrelated_version(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    current = (await practice.replay()).simulation
    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, practice.actor, practice.subject)
        scenarios = SqlScenarios(session)
        await scenarios.set_context(
            OrganizationContext(practice.actor, practice.tenant, frozenset(Permission))
        )
        original = await scenarios.get_version(practice.tenant, current.scenario_version_id)
        assert original
        second = version(
            organization_id=practice.tenant,
            scenario_id=original.scenario_id,
            number=2,
            published_by=practice.actor,
            persona_source_id=None,
        )
        await scenarios.publish(second)
    url = f"/v1/organizations/{practice.tenant}/training/{original.scenario_id}"
    headers = identity.headers(practice.token)
    assert (await identity.api.get(url, headers=headers)).json()["version_number"] == 2
    pinned = await identity.api.get(url, headers=headers, params={"version_id": str(original.id)})
    assert pinned.status_code == 200 and pinned.json()["version_number"] == 1
    assert "persona_snapshot" not in pinned.text and "facts" not in pinned.json()
    assert (
        await identity.api.get(url, headers=headers, params={"version_id": str(uuid4())})
    ).status_code == 404
    assert (
        await identity.api.get(
            url.replace(str(original.scenario_id), str(UUID(int=1))),
            headers=headers,
            params={"version_id": str(original.id)},
        )
    ).status_code == 404
