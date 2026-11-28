import asyncio
from datetime import timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.bootstrap.evaluation_work import work_transaction
from app.evaluations.application.semantic import SemanticEvaluator
from app.evaluations.application.workflow import run_evaluation
from app.evaluations.infrastructure.tables import evaluation_jobs
from app.hiring.infrastructure.repository import SqlHiring
from app.hiring.infrastructure.tables import assessments as candidate_assessments
from app.hiring.infrastructure.tables import slots as candidate_slots
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.scenarios.domain.models import Scenario, utc_now
from app.scenarios.infrastructure.repository import SqlScenarios
from app.shared.persistence.context import set_context
from app.shared.persistence.database import Database
from app.simulations.infrastructure.tables import simulations
from tests.local_identity import LocalIdentity, local_sql
from tests.test_coaching_integration import Practice
from tests.test_coaching_integration import practice as practice
from tests.test_evaluation_integration import worker_db as worker_db
from tests.test_scenario_domain import version
from tests.test_simulation_integration import _set_actor
from tests.test_simulation_integration import identity as identity

pytestmark = pytest.mark.integration


async def invite(
    identity: LocalIdentity, practice: Practice, email: str, policy: str = "WITHHELD"
) -> dict[str, Any]:
    first = (await practice.replay()).simulation.scenario_version_id
    second = version(
        organization_id=practice.tenant, published_by=practice.actor, persona_source_id=None
    )
    scenario = Scenario(
        second.scenario_id,
        practice.tenant,
        "Second hiring test",
        "Discovery",
        practice.actor,
        utc_now(),
    )
    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, practice.actor, practice.subject)
        repository = SqlScenarios(session)
        await repository.set_context(
            OrganizationContext(practice.actor, practice.tenant, frozenset(Permission))
        )
        await repository.add_scenario(scenario)
        await repository.publish(second)
    response = await identity.api.post(
        f"/v1/organizations/{practice.tenant}/hiring",
        headers=identity.headers(practice.token),
        json={
            "candidate_name": "Candidate test",
            "email": email,
            "scenario_version_ids": [str(first), str(second.id)],
            "expires_at": (utc_now() + timedelta(days=7)).isoformat(),
            "results_policy": policy,
        },
    )
    assert response.status_code == 201, response.text
    return cast(dict[str, Any], response.json())


async def test_candidate_accepts_once_runs_only_assigned_calls_and_has_no_private_report(
    practice: Practice, identity: LocalIdentity
) -> None:
    token, profile = await identity.account()
    invitation = await invite(identity, practice, profile["email"])
    assert "token_hash" not in str(invitation)
    accepted = await identity.api.post(
        "/v1/hiring/accept", headers=identity.headers(token), json={"token": invitation["token"]}
    )
    assert accepted.status_code == 200, accepted.text
    assessment = accepted.json()
    assert len(assessment["slots"]) == 2
    repeat = await identity.api.post(
        "/v1/hiring/accept", headers=identity.headers(token), json={"token": invitation["token"]}
    )
    assert repeat.status_code == 409, repeat.text
    own = await identity.api.get("/v1/hiring/me", headers=identity.headers(token))
    assert own.status_code == 200 and len(own.json()) == 1, own.text
    slot = assessment["slots"][0]
    start_url = (
        f"/v1/organizations/{practice.tenant}/hiring/{assessment['id']}/slots/{slot['id']}/start"
    )
    started = await identity.api.post(
        start_url, headers=identity.headers(token), json={"pain_hypothesis": "Candidate hypothesis"}
    )
    assert started.status_code == 201, started.text
    simulation = started.json()["simulation_id"]
    assert (
        await identity.api.post(
            start_url, headers=identity.headers(token), json={"pain_hypothesis": "Repeated start"}
        )
    ).json()["simulation_id"] == simulation
    base = f"/v1/organizations/{practice.tenant}"
    session = await identity.api.get(
        base + f"/simulations/{simulation}", headers=identity.headers(token)
    )
    assert session.status_code == 200 and session.json()["coach_mode"] == "OFF", session.text
    assert all(
        private not in session.text for private in ("state_hash", "facts", "persona_snapshot")
    )
    end = await identity.api.post(
        base + f"/simulations/{simulation}/end",
        headers=identity.headers(token),
        json={"expected_revision": 1},
    )
    assert end.status_code == 200, end.text
    for path in ("/analytics/team", "/analytics/me", "/members", "/training", "/scenarios"):
        assert (
            await identity.api.get(base + path, headers=identity.headers(token))
        ).status_code == 403
    for suffix in ("/report", "/evaluation"):
        assert (
            await identity.api.get(
                base + f"/simulations/{simulation}" + suffix, headers=identity.headers(token)
            )
        ).status_code == 403
    denied = await identity.api.get(
        base + f"/hiring/{assessment['id']}/candidate-reports/{simulation}",
        headers=identity.headers(token),
    )
    assert denied.status_code == 403, denied.text
    manager = await identity.api.get(
        base + f"/hiring/{assessment['id']}/reports/{simulation}",
        headers=identity.headers(practice.token),
    )
    assert manager.status_code == 200, manager.text
    evaluation = await identity.api.post(
        base + f"/hiring/{assessment['id']}/evaluate", headers=identity.headers(practice.token)
    )
    if evaluation.json().get("requested") == 0:
        roster = await identity.api.get(base + "/hiring", headers=identity.headers(practice.token))
        assert roster.status_code == 200, roster.text
        assert [entry["status"] for item in roster.json() for entry in item["slots"]] == [
            "ENDED",
            "NOT_STARTED",
        ]
    assert evaluation.status_code == 202 and evaluation.json()["requested"] == 1, evaluation.text


async def test_invitation_identity_tenant_expiry_revocation_and_concurrent_consumption(
    practice: Practice, identity: LocalIdentity
) -> None:
    token, profile = await identity.account()
    other, _ = await identity.account()
    invitation = await invite(identity, practice, profile["email"])
    payload = {"token": invitation["token"]}
    assert (
        await identity.api.post("/v1/hiring/accept", headers=identity.headers(other), json=payload)
    ).status_code == 404
    results = await asyncio.gather(
        *(
            identity.api.post("/v1/hiring/accept", headers=identity.headers(token), json=payload)
            for _ in range(2)
        )
    )
    assert sorted(result.status_code for result in results) in ([200, 409], [200, 404])
    accepted = next(result.json() for result in results if result.status_code == 200)
    assessment, slot = accepted["id"], accepted["slots"][0]["id"]
    base = f"/v1/organizations/{practice.tenant}/hiring/{assessment}"
    wrong = f"/v1/organizations/{uuid4()}/hiring/{assessment}"
    body = {"pain_hypothesis": "Hypothesis"}
    assert (
        await identity.api.post(
            wrong + f"/slots/{slot}/start", headers=identity.headers(token), json=body
        )
    ).status_code == 404
    assert (
        await identity.api.post(
            base + f"/slots/{slot}/start", headers=identity.headers(other), json=body
        )
    ).status_code == 404
    starts = await asyncio.gather(
        *(
            identity.api.post(
                base + f"/slots/{slot}/start", headers=identity.headers(token), json=body
            )
            for _ in range(2)
        )
    )
    assert all(result.status_code == 201 for result in starts), [result.text for result in starts]
    assert starts[0].json() == starts[1].json()
    simulation = starts[0].json()["simulation_id"]
    assert (
        await identity.api.post(
            base + f"/slots/{slot}/start",
            headers=identity.headers(token),
            json=body | {"coach_mode": "ON"},
        )
    ).status_code == 422
    response = await identity.api.patch(base + "/revoke", headers=identity.headers(practice.token))
    assert response.status_code == 200 and response.json()["status"] == "REVOKED"
    assert (
        await identity.api.get(
            f"/v1/organizations/{practice.tenant}/simulations/{simulation}",
            headers=identity.headers(token),
        )
    ).status_code == 403
    assert (
        await identity.api.post(
            base + f"/slots/{slot}/start", headers=identity.headers(token), json=body
        )
    ).status_code == 403
    assert (
        await identity.api.patch(base + "/revoke", headers=identity.headers(token))
    ).status_code == 403
    assert (
        local_sql(
            "SELECT count(*) FROM pein.audit_events "
            f"WHERE target_id='{assessment}' AND action='candidate.invitation_revoked'"
        )
        == "1"
    )
    expired = await invite(identity, practice, profile["email"])
    local_sql(
        "UPDATE pein.candidate_assessments SET created_at=now()-interval '2 days', "
        f"expires_at=now()-interval '1 day' WHERE id='{expired['assessment']['id']}'"
    )
    assert (
        await identity.api.post(
            "/v1/hiring/accept", headers=identity.headers(token), json={"token": expired["token"]}
        )
    ).status_code == 404
    staff = await invite(
        identity,
        practice,
        (await identity.api.get("/v1/me", headers=identity.headers(practice.token))).json()[
            "email"
        ],
    )
    assert (
        await identity.api.post(
            "/v1/hiring/accept",
            headers=identity.headers(practice.token),
            json={"token": staff["token"]},
        )
    ).status_code == 403


async def test_candidate_results_wait_for_entire_battery_and_manager_compares_valid_candidates(
    practice: Practice, identity: LocalIdentity, worker_db: Database
) -> None:
    candidates = []
    base = f"/v1/organizations/{practice.tenant}"
    for _ in range(2):
        token, profile = await identity.account()
        invitation = await invite(identity, practice, profile["email"], "AFTER_COMPLETION")
        accepted = await identity.api.post(
            "/v1/hiring/accept",
            headers=identity.headers(token),
            json={"token": invitation["token"]},
        )
        assert accepted.status_code == 200, accepted.text
        assessment = accepted.json()
        simulations = []
        for slot in assessment["slots"]:
            response = await identity.api.post(
                base + f"/hiring/{assessment['id']}/slots/{slot['id']}/start",
                headers=identity.headers(token),
                json={"pain_hypothesis": "Hypothesis"},
            )
            assert response.status_code == 201, response.text
            simulation = response.json()["simulation_id"]
            ending = await identity.api.post(
                base + f"/simulations/{simulation}/end",
                headers=identity.headers(token),
                json={"expected_revision": 1},
            )
            assert ending.status_code == 200, ending.text
            simulations.append(simulation)
            if len(simulations) == 1:
                assert (
                    await identity.api.get(
                        base + f"/hiring/{assessment['id']}/candidate-reports/{simulation}",
                        headers=identity.headers(token),
                    )
                ).status_code == 403
        available = await identity.api.get(
            base + f"/hiring/{assessment['id']}/candidate-reports/{simulations[0]}",
            headers=identity.headers(token),
        )
        assert available.status_code == 200, available.text
        assert (
            await identity.api.get(
                base + f"/simulations/{simulations[0]}/report", headers=identity.headers(token)
            )
        ).status_code == 403
        requested = await identity.api.post(
            base + f"/hiring/{assessment['id']}/evaluate", headers=identity.headers(practice.token)
        )
        assert requested.status_code == 202 and requested.json()["requested"] == 2, requested.text
        for simulation in simulations:
            report = (
                await identity.api.get(
                    base + f"/hiring/{assessment['id']}/reports/{simulation}",
                    headers=identity.headers(practice.token),
                )
            ).json()
            job = UUID(report["evaluation"]["id"])
            local_sql(
                "UPDATE pein.evaluation_jobs SET available_at=now()+interval '1 hour' "
                f"WHERE id='{job}' AND status='PENDING'"
            )
            await run_evaluation(
                lambda: work_transaction(worker_db),
                SemanticEvaluator(FakeStructuredLLMAdapter()),
                job,
                lambda: utc_now() + timedelta(hours=1, seconds=1),
            )
        candidates.append((token, assessment, simulations))
    first, second = candidates
    report = await identity.api.get(
        base + f"/hiring/{first[1]['id']}/candidate-reports/{first[2][0]}",
        headers=identity.headers(first[0]),
    )
    assert report.json()["evaluation"]["status"] == "COMPLETED"
    assert (
        await identity.api.get(
            base + f"/hiring/{second[1]['id']}/candidate-reports/{second[2][0]}",
            headers=identity.headers(first[0]),
        )
    ).status_code == 404
    comparison = await identity.api.get(
        base + "/hiring/comparison",
        headers=identity.headers(practice.token),
        params=[("assessment", first[1]["id"]), ("assessment", second[1]["id"])],
    )
    assert comparison.status_code == 200 and len(comparison.json()) == 1, comparison.text
    assert len(comparison.json()[0]["scores"]) == 2
    assert comparison.json()[0]["assisted"] is False
    denied = await identity.api.get(
        base + "/hiring/comparison",
        headers=identity.headers(first[0]),
        params=[("assessment", first[1]["id"]), ("assessment", second[1]["id"])],
    )
    assert denied.status_code == 403


async def test_candidate_rls_enforces_ownership_result_policy_and_expiry(
    practice: Practice, identity: LocalIdentity
) -> None:
    token, profile = await identity.account()
    actor, subject = UUID(profile["id"]), identity.subjects[-1]
    invitation = await invite(identity, practice, profile["email"])
    accepted = await identity.api.post(
        "/v1/hiring/accept",
        headers=identity.headers(token),
        json={"token": invitation["token"]},
    )
    assessment = accepted.json()
    slot_id = UUID(assessment["slots"][0]["id"])
    base = f"/v1/organizations/{practice.tenant}"
    started = await identity.api.post(
        base + f"/hiring/{assessment['id']}/slots/{slot_id}/start",
        headers=identity.headers(token),
        json={"pain_hypothesis": "Hypothesis"},
    )
    simulation_id = UUID(started.json()["simulation_id"])
    assert (
        await identity.api.post(
            base + f"/simulations/{simulation_id}/end",
            headers=identity.headers(token),
            json={"expected_revision": 1},
        )
    ).status_code == 200
    assert (
        await identity.api.post(
            base + f"/hiring/{assessment['id']}/evaluate",
            headers=identity.headers(practice.token),
        )
    ).status_code == 202
    context = OrganizationContext(actor, practice.tenant, frozenset({Permission.ORGANIZATION_READ}))
    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, actor, subject)
        hiring = SqlHiring(session)
        await hiring.set_context(context)
        slot = await hiring.slot(practice.tenant, UUID(assessment["id"]), slot_id)
        assert slot is not None
        await hiring.scope(context, slot, report=True)
        # A spoofed manager flag cannot substitute an actual active staff role.
        await set_context(session, can_manage_hiring="true")
        assert (await session.execute(select(evaluation_jobs))).all() == []
        assert len((await session.execute(select(candidate_assessments))).all()) == 1
        assert (
            await session.execute(
                select(simulations).where(simulations.c.id == practice.simulation_id)
            )
        ).all() == []
        assert (
            await session.execute(
                text("UPDATE pein.simulations SET revision=revision+1 WHERE id=:id RETURNING id"),
                {"id": practice.simulation_id},
            )
        ).all() == []
        with pytest.raises(DBAPIError):
            async with session.begin_nested():
                await session.execute(
                    candidate_slots.delete().where(candidate_slots.c.id == slot_id)
                )
    local_sql(
        "UPDATE pein.candidate_assessments SET created_at=now()-interval '2 days', "
        f"expires_at=now()-interval '1 day' WHERE id='{assessment['id']}'"
    )
    assert (
        await identity.api.get(
            base + f"/simulations/{simulation_id}", headers=identity.headers(token)
        )
    ).status_code == 403
    assert (
        await identity.api.post(
            base + f"/hiring/{assessment['id']}/slots/{slot_id}/start",
            headers=identity.headers(token),
            json={"pain_hypothesis": "Expired"},
        )
    ).status_code == 403
