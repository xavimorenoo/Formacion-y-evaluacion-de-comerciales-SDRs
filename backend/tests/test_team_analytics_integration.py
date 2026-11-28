from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import ProgrammingError

from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.analytics.infrastructure.team_repository import SqlTeamAnalytics
from app.bootstrap.evaluation_work import work_transaction
from app.evaluations.application.semantic import SemanticEvaluator
from app.evaluations.application.workflow import run_evaluation
from app.evaluations.infrastructure.repository import SqlEvaluationJobs
from app.organizations.application.organizations import OrganizationAccess
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.organizations.infrastructure.repository import SqlOrganizations
from app.scenarios.domain.models import utc_now
from app.shared.persistence.database import Database
from tests.local_identity import LocalIdentity, local_sql
from tests.test_coaching_integration import Practice
from tests.test_coaching_integration import practice as practice
from tests.test_evaluation_integration import worker_db as worker_db
from tests.test_simulation_integration import _set_actor
from tests.test_simulation_integration import identity as identity

pytestmark = pytest.mark.integration


async def member(
    identity: LocalIdentity, practice: Practice, role: str = "SDR"
) -> tuple[str, UUID, UUID]:
    token, profile = await identity.account()
    response = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/members",
        headers=identity.headers(practice.token),
        json={"user_id": profile["id"], "roles": [role]},
    )
    assert response.status_code == 201, response.text
    return token, UUID(response.json()["id"]), UUID(profile["id"])


async def start(identity: LocalIdentity, practice: Practice, token: str) -> UUID:
    version = (await practice.replay()).simulation.scenario_version_id
    response = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/simulations",
        headers=identity.headers(token),
        json={"scenario_version_id": str(version), "pain_hypothesis": "Hipótesis de prueba"},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


async def evaluate(
    identity: LocalIdentity, practice: Practice, worker_db: Database, token: str, simulation: UUID
) -> None:
    base = f"/v1/organizations/{practice.tenant}/simulations/{simulation}"
    end = await identity.api.post(
        base + "/end", headers=identity.headers(token), json={"expected_revision": 1}
    )
    assert end.status_code == 200, end.text
    response = await identity.api.post(base + "/evaluation", headers=identity.headers(token))
    assert response.status_code == 202, response.text
    job = UUID(response.json()["id"])
    local_sql(
        "UPDATE pein.evaluation_jobs SET available_at = now() + interval '1 hour' "
        f"WHERE id = '{job}'"
    )
    await run_evaluation(
        lambda: work_transaction(worker_db),
        SemanticEvaluator(FakeStructuredLLMAdapter()),
        job,
        lambda: utc_now() + timedelta(hours=1, seconds=1),
    )


async def test_manager_team_detail_and_readonly_reports_are_tenant_scoped_and_candidate_free(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
) -> None:
    token, participant, _ = await member(identity, practice)
    other, other_participant, _ = await member(identity, practice)
    manager_token, _, _ = await member(identity, practice, "SalesManager")
    first = await start(identity, practice, token)
    second = await start(identity, practice, other)
    await evaluate(identity, practice, worker_db, token, first)
    await evaluate(identity, practice, worker_db, other, second)
    url = f"/v1/organizations/{practice.tenant}/analytics/team"
    headers = identity.headers(manager_token)
    response = await identity.api.get(url, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["total_members"] == 2 and data["total_attempts"] == 2
    assert data["series"][0]["evaluated_attempts"] == 2 and len(data["comparisons"]) == 1
    assert data["series"][0]["common_weaknesses"] == []
    assert all(
        private not in response.text
        for private in ("pain_hypothesis", "transcript", "persona_snapshot", "source_hash")
    )
    detail = await identity.api.get(url + f"/{participant}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["dashboard"]["total_attempts"] == 1
    report = await identity.api.get(url + f"/{participant}/reports/{first}", headers=headers)
    assert report.status_code == 200, report.text
    assert report.json()["evaluation"]["status"] == "COMPLETED"
    assert (
        await identity.api.get(url + f"/{other_participant}/reports/{first}", headers=headers)
    ).status_code == 404
    # Team visibility is deliberately absent from ordinary practice/report/job endpoints.
    ordinary = f"/v1/organizations/{practice.tenant}/simulations/{first}"
    for suffix in ("", "/report", "/evaluation"):
        assert (await identity.api.get(ordinary + suffix, headers=headers)).status_code == 404
    assert (await identity.api.post(ordinary + "/evaluation", headers=headers)).status_code == 404
    active = await start(identity, practice, token)
    assert (
        await identity.api.get(url + f"/{participant}/reports/{active}", headers=headers)
    ).status_code == 404
    assert (
        await identity.api.get(url.replace(str(practice.tenant), str(uuid4())), headers=headers)
    ).status_code == 404
    for role in ("Coach", "Candidate", "SDR"):
        denied, _, _ = await member(identity, practice, role)
        assert (await identity.api.get(url, headers=identity.headers(denied))).status_code == 403
    assert (
        await identity.api.get(url, headers=identity.headers(practice.token))
    ).status_code == 200
    assert (await identity.api.get(url)).status_code == 401
    filtered = await identity.api.get(url, headers=headers, params={"assistance": "ASSISTED"})
    assert filtered.json()["total_attempts"] == 0 and filtered.json()["series"] == []
    assert (await identity.api.get(url, headers=headers, params={"search": "%"})).json()[
        "total_members"
    ] == 0
    revoked = await identity.api.patch(
        f"/v1/organizations/{practice.tenant}/members/{participant}",
        headers=identity.headers(practice.token),
        json={"roles": ["SDR"], "active": False},
    )
    assert revoked.status_code == 200
    assert (await identity.api.get(url + f"/{participant}", headers=headers)).status_code == 404
    assert (
        await identity.api.get(url + f"/{participant}/reports/{first}", headers=headers)
    ).status_code == 404


async def test_manager_assignments_are_idempotent_cancelable_and_reflected_on_sdr(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    token, participant, _ = await member(identity, practice)
    manager_token, _, _ = await member(identity, practice, "SalesManager")
    url = f"/v1/organizations/{practice.tenant}/analytics/team"
    headers = identity.headers(manager_token)
    version = (await practice.replay()).simulation.scenario_version_id
    payload = {"participant_membership_id": str(participant), "scenario_version_id": str(version)}
    response = await identity.api.post(url + "/assignments", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    assignment = response.json()["assignment"]["id"]
    repeat = await identity.api.post(url + "/assignments", headers=headers, json=payload)
    assert repeat.status_code == 201 and repeat.json()["assignment"]["id"] == assignment
    own = f"/v1/organizations/{practice.tenant}/analytics/me"
    assert (
        len((await identity.api.get(own, headers=identity.headers(token))).json()["assignments"])
        == 1
    )
    team = (await identity.api.get(url, headers=headers)).json()
    assert team["members"][0]["pending_assignments"] == 1 and team["total_assignments"] == 1
    # No date/history filter changes the assignment roster.
    assert (await identity.api.get(url, headers=headers, params={"assistance": "ASSISTED"})).json()[
        "total_assignments"
    ] == 1
    for due in (utc_now() - timedelta(days=1), utc_now() + timedelta(days=366)):
        assert (
            await identity.api.post(
                url + "/assignments", headers=headers, json=payload | {"due_at": due.isoformat()}
            )
        ).status_code == 422
    different_due = await identity.api.post(
        url + "/assignments",
        headers=headers,
        json=payload | {"due_at": (utc_now() + timedelta(days=3)).isoformat()},
    )
    assert different_due.status_code == 409
    assert (
        await identity.api.post(url + "/assignments", headers=identity.headers(token), json=payload)
    ).status_code == 403
    assert (
        await identity.api.post(
            url + "/assignments",
            headers=headers,
            json=payload | {"participant_membership_id": str(uuid4())},
        )
    ).status_code == 404
    assert (
        await identity.api.post(
            url + "/assignments",
            headers=headers,
            json=payload | {"scenario_version_id": str(uuid4())},
        )
    ).status_code == 404
    cancel = url + f"/assignments/{assignment}/cancel"
    assert (await identity.api.patch(cancel, headers=headers)).status_code == 200
    assert (await identity.api.patch(cancel, headers=headers)).status_code == 200
    assert (await identity.api.get(own, headers=identity.headers(token))).json()[
        "assignments"
    ] == []
    recreated = await identity.api.post(url + "/assignments", headers=headers, json=payload)
    assert recreated.status_code == 201 and recreated.json()["assignment"]["id"] != assignment
    assert (
        local_sql(
            f"SELECT count(*) FROM pein.audit_events WHERE organization_id = '{practice.tenant}' "
            "AND action IN ('assignment.created', 'assignment.cancelled')"
        )
        == "3"
    )


async def test_rls_team_visibility_never_grants_foreign_evaluation_writes(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    token, participant, _ = await member(identity, practice)
    manager_token, _, manager_actor = await member(identity, practice, "SalesManager")
    simulation = await start(identity, practice, token)
    ended = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/simulations/{simulation}/end",
        headers=identity.headers(token),
        json={"expected_revision": 1},
    )
    assert ended.status_code == 200
    manager_subject = identity.subjects[-1]
    # Load replay as participant, then verify a read-authorized manager still cannot insert a job.
    profile = (await identity.api.get("/v1/me", headers=identity.headers(token))).json()
    actor = UUID(profile["id"])
    from app.simulations.infrastructure.repository import SqlSimulations

    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, actor, identity.subjects[-2])
        reader = SqlSimulations(session)
        await reader.set_context(OrganizationContext(actor, practice.tenant, frozenset(Permission)))
        replay = await reader.replay(practice.tenant, simulation)
        assert replay is not None
    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, manager_actor, manager_subject)
        context = await OrganizationAccess(SqlOrganizations(session)).authorize(
            manager_actor, practice.tenant, Permission.ANALYTICS_READ_TEAM
        )
        await SqlTeamAnalytics(session).set_context(context)
        with pytest.raises(ProgrammingError) as denied:
            async with session.begin_nested():
                await SqlEvaluationJobs(session).request(replay, utc_now())
        assert getattr(denied.value.orig, "sqlstate", None) == "42501"
    assert (
        await identity.api.get(
            f"/v1/organizations/{practice.tenant}/analytics/team/{participant}",
            headers=identity.headers(manager_token),
        )
    ).status_code == 200


async def test_manager_with_access_to_two_companies_cannot_mix_members_calls_or_versions(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    token, participant, actor = await member(identity, practice)
    manager_token, manager_member, _ = await member(identity, practice, "SalesManager")
    own_call = await start(identity, practice, token)
    foreign = await identity.organization(manager_token)
    foreign_base = f"/v1/organizations/{foreign['id']}"
    headers = identity.headers(manager_token)
    added = await identity.api.post(
        foreign_base + "/members",
        headers=headers,
        json={"user_id": str(actor), "roles": ["SDR"]},
    )
    assert added.status_code == 201
    foreign_member = added.json()["id"]
    draft = await identity.api.post(
        foreign_base + "/scenarios",
        headers=headers,
        json={"title": "Escenario de otra empresa", "description": "Aislamiento de empresa."},
    )
    assert draft.status_code == 201
    published = await identity.api.post(
        foreign_base + f"/scenarios/{draft.json()['id']}/publish",
        headers=headers,
        json={"revision": draft.json()["draft"]["revision"]},
    )
    assert published.status_code == 201
    foreign_version = published.json()["id"]
    started = await identity.api.post(
        foreign_base + "/simulations",
        headers=identity.headers(token),
        json={"scenario_version_id": foreign_version, "pain_hypothesis": "Empresa B"},
    )
    assert started.status_code == 201
    foreign_call = started.json()["id"]
    assert (
        await identity.api.post(
            foreign_base + f"/simulations/{foreign_call}/end",
            headers=identity.headers(token),
            json={"expected_revision": 1},
        )
    ).status_code == 200
    assert (
        await identity.api.get(
            foreign_base + f"/analytics/team/{foreign_member}/reports/{foreign_call}",
            headers=headers,
        )
    ).status_code == 200
    url = f"/v1/organizations/{practice.tenant}/analytics/team"
    response = await identity.api.get(url, headers=headers)
    assert response.status_code == 200
    assert response.json()["total_attempts"] == 1
    assert "Escenario de otra empresa" not in response.text
    for suffix in (
        f"/{foreign_member}",
        f"/{participant}/reports/{foreign_call}",
        f"/{foreign_member}/reports/{own_call}",
    ):
        assert (await identity.api.get(url + suffix, headers=headers)).status_code == 404
    version = (await practice.replay()).simulation.scenario_version_id
    for target, selected in ((foreign_member, str(version)), (str(participant), foreign_version)):
        assert (
            await identity.api.post(
                url + "/assignments",
                headers=headers,
                json={"participant_membership_id": target, "scenario_version_id": selected},
            )
        ).status_code == 404
    revoked = await identity.api.patch(
        f"/v1/organizations/{practice.tenant}/members/{manager_member}",
        headers=identity.headers(practice.token),
        json={"roles": ["Coach"], "active": True},
    )
    assert revoked.status_code == 200
    assert (await identity.api.get(url, headers=headers)).status_code == 403
    assert (
        await identity.api.post(
            url + "/assignments",
            headers=headers,
            json={
                "participant_membership_id": str(participant),
                "scenario_version_id": str(version),
            },
        )
    ).status_code == 403
