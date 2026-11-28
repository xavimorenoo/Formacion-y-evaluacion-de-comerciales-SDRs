from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import pytest

from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.analytics.domain.benchmarks import BenchmarkEntry
from app.analytics.infrastructure.benchmarks import SqlBenchmarks
from app.bootstrap.evaluation_work import work_transaction
from app.coaching.domain.models import CoachAction, CoachMode
from app.evaluations.application.semantic import SemanticEvaluator
from app.evaluations.application.workflow import run_evaluation
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.scenarios.domain.models import utc_now
from app.shared.persistence.database import Database
from app.simulations.domain.lineage import effective_replay
from tests.local_identity import LocalIdentity, local_sql
from tests.test_coaching_integration import Practice
from tests.test_coaching_integration import practice as practice
from tests.test_evaluation_integration import request_job
from tests.test_evaluation_integration import worker_db as worker_db
from tests.test_simulation_integration import _set_actor
from tests.test_simulation_integration import identity as identity
from tests.test_team_analytics_integration import member

pytestmark = pytest.mark.integration


async def test_benchmark_exact_version_history_and_completed_series(
    practice: Practice,
    identity: LocalIdentity,
    worker_db: Database,
) -> None:
    headers = identity.headers(practice.token)
    version = (await practice.replay()).simulation.scenario_version_id
    base = f"/v1/organizations/{practice.tenant}"
    url = base + f"/benchmarks/{version}"
    running = await identity.api.get(url, headers=headers)
    assert running.status_code == 200, running.text
    assert running.headers["cache-control"] == "no-store"
    assert running.json()["history"][0]["number"] == 1
    assert running.json()["history"][0]["overall"] is None and not running.json()["series"]
    job = await request_job(practice, identity)
    await run_evaluation(
        lambda: work_transaction(worker_db),
        SemanticEvaluator(FakeStructuredLLMAdapter()),
        job.id,
        lambda: utc_now() + timedelta(hours=1, seconds=1),
    )
    again = await identity.api.post(
        base + "/simulations",
        headers=headers,
        json={
            "scenario_version_id": str(version),
            "pain_hypothesis": "Mi segunda hipótesis.",
            "coach_mode": "ON",
        },
    )
    assert again.status_code == 201, again.text
    assert again.json()["id"] != str(practice.simulation_id)
    second = replace(practice, simulation_id=UUID(again.json()["id"]))
    job = await request_job(second, identity)
    await run_evaluation(
        lambda: work_transaction(worker_db),
        SemanticEvaluator(FakeStructuredLLMAdapter()),
        job.id,
        lambda: utc_now() + timedelta(hours=1, seconds=1),
    )
    response = await identity.api.get(url, headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["version"]["scenario_version_id"] == str(version)
    assert data["total_attempts"] == 2
    assert [item["number"] for item in data["history"]] == [2, 1]
    assert len(data["series"]) == 1 and len(data["series"][0]["attempts"]) == 2
    assert data["series"][0]["conditions"]["modality"] == "TEXT"
    assert data["series"][0]["metrics"][0]["delta"] is not None
    catalog = await identity.api.get(base + "/benchmarks", headers=headers)
    assert catalog.status_code == 200 and catalog.json()[0]["total_attempts"] == 2
    report = await identity.api.get(
        base + f"/simulations/{practice.simulation_id}/report", headers=headers
    )
    assert report.json()["scenario_version_id"] == str(version)
    for private in ("pain_hypothesis", "transcript", "lease_token", "eligible_fact_keys", "turns"):
        assert private not in response.text
    assert (await identity.api.get(url, headers=headers, params={"page": 0})).status_code == 422


async def test_benchmarks_are_own_only_and_deny_candidates_tenants_and_revoked_members(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    version = (await practice.replay()).simulation.scenario_version_id
    base = f"/v1/organizations/{practice.tenant}/benchmarks"
    sdr, membership, _ = await member(identity, practice)
    candidate, _, _ = await member(identity, practice, "Candidate")
    manager, _, _ = await member(identity, practice, "SalesManager")
    for token in (sdr, manager):
        data = await identity.api.get(base + f"/{version}", headers=identity.headers(token))
        assert data.status_code == 200 and data.json()["total_attempts"] == 0
        assert (await identity.api.get(base, headers=identity.headers(token))).json() == []
    assert (await identity.api.get(base, headers=identity.headers(candidate))).status_code == 403
    assert (await identity.api.get(base)).status_code == 401
    assert (
        await identity.api.get(base + f"/{uuid4()}", headers=identity.headers(sdr))
    ).status_code == 404
    assert (
        await identity.api.get(
            base.replace(str(practice.tenant), str(uuid4())), headers=identity.headers(sdr)
        )
    ).status_code in {403, 404}
    local_sql(f"UPDATE pein.organization_memberships SET active=false WHERE id='{membership}';")
    assert (await identity.api.get(base, headers=identity.headers(sdr))).status_code in {403, 404}


async def test_modality_uses_effective_ancestor_turns_and_ignores_discarded_audio(
    practice: Practice,
) -> None:
    prefix = await practice.turn("prefix")
    await practice.turn("error")
    discarded = (await practice.replay()).turns[-2]

    def audio(turn_ids: tuple[UUID, ...], model: str) -> None:
        ids = ",".join(f"'{value}'" for value in turn_ids)
        local_sql(f"""
            INSERT INTO pein.simulation_voice_segments
            (id,organization_id,simulation_id,branch_id,speaker,text,provider,model,mime_type,
             byte_count,duration_ms,latency_ms,created_at,base_revision,command_id,turn_id)
            SELECT gen_random_uuid(),t.organization_id,t.simulation_id,t.branch_id,t.speaker,
             t.text,'fake','{model}','audio/wav',44,250,0,now(),c.expected_revision,
             CASE WHEN t.speaker='SDR' THEN t.command_id END,
             CASE WHEN t.speaker='PROSPECT' THEN t.id END
            FROM pein.simulation_turns t JOIN pein.simulation_commands c
             ON c.organization_id=t.organization_id AND c.simulation_id=t.simulation_id
             AND c.id=t.command_id
            WHERE t.organization_id='{practice.tenant}'
             AND t.simulation_id='{practice.simulation_id}'
             AND t.id IN ({ids});
        """)

    async def projected() -> BenchmarkEntry:
        async with practice.database.sessions() as session, session.begin():
            await _set_actor(session, practice.actor, practice.subject)
            repo = SqlBenchmarks(session)
            await repo.set_context(
                OrganizationContext(practice.actor, practice.tenant, frozenset(Permission))
            )
            return (
                await repo.entries(practice.tenant, prefix.simulation.scenario_version_id, 100)
            )[0]

    audio((discarded.id,), "discarded")
    await practice.action(CoachAction.REWIND)
    current = await practice.turn("next")
    await practice.action(CoachAction.MODE, CoachMode.OFF)
    assert (await projected()).modality == "TEXT"
    audio((prefix.turns[0].id,), "current")
    assert (await projected()).modality == "MIXED"
    # Retained parent prefix + the new child route, excluding the discarded pair.
    retained = tuple(
        turn.id for turn in effective_replay(current).turns if turn.id != prefix.turns[0].id
    )
    audio(retained, "current")
    result = await projected()
    assert result.modality == "VOICE"
    assert all("discarded" not in profile for profile in result.voice_profiles)
