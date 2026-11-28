import subprocess
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.pool import QueuePool

from app.ai.application.contracts import LLMFailure
from app.bootstrap.application import create_app
from app.bootstrap.authentication import SessionAccess
from app.bootstrap.infrastructure import Infrastructure
from app.bootstrap.settings import Settings
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.organizations.infrastructure.repository import SqlOrganizations
from app.scenarios.domain.models import Scenario
from app.scenarios.infrastructure.repository import SqlScenarios
from app.shared.errors import AccessDenied, AuthenticationRequired, ResourceNotFound
from app.shared.persistence.context import set_context
from app.shared.persistence.database import Database
from app.simulations.application.conversation_analyzer import HybridConversationAnalyzer
from app.simulations.application.service import SimulationRunner
from app.simulations.domain.models import (
    AnalysisContext,
    EventType,
    LossReason,
    Outcome,
    PainSpeaker,
    ProspectAct,
    ProspectContext,
    ProspectPlan,
    QuestionKind,
    SimulationStatus,
    Speaker,
    TurnObservation,
)
from app.simulations.infrastructure.fake_llm import FakeLLMAdapter
from app.simulations.infrastructure.repository import SqlSimulations
from tests.local_identity import LocalIdentity, local_sql
from tests.test_scenario_domain import NOW, persona, version

pytestmark = pytest.mark.integration


@pytest.fixture
async def identity() -> AsyncIterator[LocalIdentity]:
    key = LocalIdentity.admin_key()
    app = create_app(Settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api,
        httpx.AsyncClient(
            base_url="http://127.0.0.1:15421/auth/v1",
            headers={"apikey": key, "Authorization": "Bearer " + key},
        ) as auth,
    ):
        fixture = LocalIdentity(auth, api)
        try:
            yield fixture
        finally:
            await fixture.cleanup()


async def test_complete_call_is_persisted_replayed_and_isolated_by_rls(
    identity: LocalIdentity,
) -> None:
    admin_token, admin_profile = await identity.account()
    admin_subject = identity.subjects[-1]
    _staff_token, staff_profile = await identity.account()
    staff_subject = identity.subjects[-1]
    _candidate_token, candidate_profile = await identity.account()
    candidate_subject = identity.subjects[-1]
    foreign_token, foreign_profile = await identity.account()
    foreign_subject = identity.subjects[-1]
    organization = await identity.organization(admin_token)
    foreign_organization = await identity.organization(foreign_token)
    tenant = UUID(organization["id"])
    foreign_tenant = UUID(foreign_organization["id"])
    actor = UUID(admin_profile["id"])
    staff = UUID(staff_profile["id"])
    candidate = UUID(candidate_profile["id"])
    foreign_actor = UUID(foreign_profile["id"])

    for profile, role in ((staff_profile, "SDR"), (candidate_profile, "Candidate")):
        response = await identity.api.post(
            f"/v1/organizations/{tenant}/members",
            headers=identity.headers(admin_token),
            json={"user_id": profile["id"], "roles": [role]},
        )
        assert response.status_code == 201, response.text

    scenario = Scenario(
        uuid4(),
        tenant,
        "Práctica determinista",
        "Descubrir el problema y su impacto antes de pedir la reunión.",
        actor,
        NOW,
    )
    sealed = version(
        organization_id=tenant,
        scenario_id=scenario.id,
        persona_source_id=None,
        persona=replace(persona(), skepticism=0),
        published_by=actor,
    )
    observations = {
        "problema": TurnObservation(
            QuestionKind.OPEN,
            ("expired_certification",),
            pain_speaker=PainSpeaker.PROSPECT,
        ),
        "impacto": TurnObservation(QuestionKind.OPEN, ("lost_contract",)),
        "reunion": TurnObservation(meeting_requested=True),
    }
    adapter = FakeLLMAdapter(
        observations=observations,
        plans=(
            ProspectPlan("La certificación caducó.", reveal_fact_keys=("expired_certification",)),
            ProspectPlan("Perdimos un contrato.", reveal_fact_keys=("lost_contract",)),
            ProspectPlan("De acuerdo, agendemos.", ProspectAct.ACCEPT_MEETING),
        ),
    )
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            scenarios = SqlScenarios(session)
            await scenarios.set_context(OrganizationContext(actor, tenant, frozenset(Permission)))
            await scenarios.add_scenario(scenario)
            await scenarios.publish(sealed)

        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            runner = _runner(session, adapter)
            start = await runner.start(
                actor,
                tenant,
                sealed.id,
                "La certificación bloquea oportunidades comerciales.",
                22,
                NOW,
            )
        simulation_id = start.simulation.id

        first_command = uuid4()
        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            first = await _runner(session, adapter).take_turn(
                actor,
                tenant,
                simulation_id,
                first_command,
                1,
                "problema",
                NOW + timedelta(minutes=1),
            )
        assert first.revision == 2
        assert "lost_contract" not in {
            fact.key for fact in adapter.received_contexts[0].available_facts
        }

        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            duplicate = await _runner(session, adapter).take_turn(
                actor,
                tenant,
                simulation_id,
                first_command,
                1,
                "problema",
                NOW + timedelta(minutes=2),
            )
        assert duplicate == first
        assert len(adapter.received_contexts) == 1

        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            second = await _runner(session, adapter).take_turn(
                actor,
                tenant,
                simulation_id,
                uuid4(),
                2,
                "impacto",
                NOW + timedelta(minutes=2),
            )
        assert second.revision == 3
        assert "lost_contract" in {
            fact.key for fact in adapter.received_contexts[1].available_facts
        }

        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            final = await _runner(session, adapter).take_turn(
                actor,
                tenant,
                simulation_id,
                uuid4(),
                3,
                "reunion",
                NOW + timedelta(minutes=3),
            )
        assert final.status is SimulationStatus.ENDED
        assert final.outcome is Outcome.QUALIFIED_MEETING_BOOKED

        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            replay = await _runner(session, adapter).replay(actor, tenant, simulation_id)
        assert replay.simulation.revision == 4
        assert replay.simulation.outcome is Outcome.QUALIFIED_MEETING_BOOKED
        assert [turn.speaker for turn in replay.turns] == [Speaker.SDR, Speaker.PROSPECT] * 3
        assert [turn.turn_index for turn in replay.turns] == list(range(1, 7))
        assert [event.sequence for event in replay.events] == list(
            range(1, replay.simulation.event_sequence + 1)
        )
        assert replay.events[0].event_type is EventType.SIMULATION_STARTED
        assert replay.events[-1].event_type is EventType.SIMULATION_ENDED
        assert len(replay.snapshots) == 4
        assert replay.snapshots[0].command_id is None
        assert replay.snapshots[1].command_id == first_command
        assert len({snapshot.state_hash for snapshot in replay.snapshots}) == 3
        assert {fact.fact_key for fact in replay.discovered_facts} == {
            "expired_certification",
            "lost_contract",
        }

        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            idle = await _runner(session, adapter).start(
                actor, tenant, sealed.id, "Hipótesis de una llamada inactiva.", 23, NOW
            )
        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            expired = await _runner(session, adapter).expire_due(
                actor, tenant, idle.simulation.id, NOW + timedelta(minutes=10)
            )
        assert expired.simulation.status is SimulationStatus.ENDED
        assert expired.simulation.outcome is Outcome.LOST
        assert expired.simulation.loss_reason is LossReason.TIME_EXPIRED
        assert expired.turns == ()
        assert expired.events[-1].event_type is EventType.SIMULATION_ENDED
        assert len(expired.snapshots) == 2
        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, admin_subject)
            repeated_expiration = await _runner(session, adapter).expire_due(
                actor, tenant, idle.simulation.id, NOW + timedelta(minutes=11)
            )
        assert repeated_expiration.simulation == expired.simulation
        assert len(repeated_expiration.events) == len(expired.events)

        async with database.sessions() as session, session.begin():
            await _set_actor(session, staff, staff_subject)
            with pytest.raises(ResourceNotFound):
                await _runner(session, FakeLLMAdapter()).replay(staff, tenant, simulation_id)

        async with database.sessions() as session, session.begin():
            await _set_actor(session, foreign_actor, foreign_subject)
            with pytest.raises(ResourceNotFound):
                await _runner(session, FakeLLMAdapter()).replay(
                    foreign_actor, foreign_tenant, simulation_id
                )

        async with database.sessions() as session, session.begin():
            await _set_actor(session, candidate, candidate_subject)
            with pytest.raises(AccessDenied):
                await _runner(session, FakeLLMAdapter()).replay(candidate, tenant, simulation_id)

        with pytest.raises(subprocess.CalledProcessError) as inconsistent:
            local_sql(
                "BEGIN; SET CONSTRAINTS ALL DEFERRED; "
                "UPDATE pein.simulations SET active_branch_id = NULL "
                f"WHERE id = '{simulation_id}'; COMMIT;"
            )
        assert "simulation active branch is inconsistent" in inconsistent.value.stderr
    finally:
        await database.close()


async def test_training_and_simulation_http_api_expose_only_the_public_experience(
    identity: LocalIdentity,
) -> None:
    token, _profile = await identity.account()
    organization = await identity.organization(token)
    tenant = organization["id"]
    headers = identity.headers(token)

    created = await identity.api.post(
        f"/v1/organizations/{tenant}/scenarios",
        headers=headers,
        json={
            "title": "Descubrimiento por texto",
            "description": "Comprender el problema antes de proponer una reunión.",
        },
    )
    assert created.status_code == 201, created.text
    scenario = created.json()
    published = await identity.api.post(
        f"/v1/organizations/{tenant}/scenarios/{scenario['id']}/publish",
        headers=headers,
        json={"revision": scenario["draft"]["revision"]},
    )
    assert published.status_code == 201, published.text

    catalog = await identity.api.get(f"/v1/organizations/{tenant}/training", headers=headers)
    assert catalog.status_code == 200, catalog.text
    assert [item["scenario_id"] for item in catalog.json()["scenarios"]] == [scenario["id"]]

    briefing = await identity.api.get(
        f"/v1/organizations/{tenant}/training/{scenario['id']}", headers=headers
    )
    assert briefing.status_code == 200, briefing.text
    briefing_data = briefing.json()
    serialized_briefing = briefing.text
    assert briefing_data["scenario_version_id"] == published.json()["id"]
    assert "persona" not in serialized_briefing
    assert "facts" not in serialized_briefing
    assert "objections" not in serialized_briefing

    started = await identity.api.post(
        f"/v1/organizations/{tenant}/simulations",
        headers=headers,
        json={
            "scenario_version_id": briefing_data["scenario_version_id"],
            "pain_hypothesis": "Puede haber una necesidad operativa sin resolver.",
        },
    )
    assert started.status_code == 201, started.text
    simulation = started.json()
    assert simulation["status"] == "RUNNING"
    assert simulation["revision"] == 1
    assert simulation["turns"] == []

    restored = await identity.api.get(
        f"/v1/organizations/{tenant}/simulations/{simulation['id']}", headers=headers
    )
    assert restored.status_code == 200, restored.text
    assert restored.json() == simulation

    ended = await identity.api.post(
        f"/v1/organizations/{tenant}/simulations/{simulation['id']}/end",
        headers=headers,
        json={"expected_revision": 1},
    )
    assert ended.status_code == 200, ended.text
    assert ended.json()["status"] == "ENDED"
    assert ended.json()["outcome"] == "INCOMPLETE"

    repeated = await identity.api.post(
        f"/v1/organizations/{tenant}/simulations/{simulation['id']}/end",
        headers=headers,
        json={"expected_revision": 1},
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json() == ended.json()


def _runner(session: AsyncSession, adapter: FakeLLMAdapter) -> SimulationRunner:
    return SimulationRunner(
        SqlSimulations(session),
        SqlScenarios(session),
        SqlOrganizations(session),
        adapter,
        adapter,
    )


async def _set_actor(session: AsyncSession, actor: UUID, subject: UUID) -> None:
    await set_context(session, user_id=str(actor), auth_subject=str(subject))


@pytest.mark.parametrize("mode", ["success", "fail", "revoke", "analysis_fail"])
async def test_provider_turn_has_a_durable_private_lease_without_open_sql_transaction(
    identity: LocalIdentity,
    mode: str,
) -> None:
    token, _profile = await identity.account()
    subject = identity.subjects[-1]
    foreign_token, _foreign = await identity.account()
    organization = await identity.organization(token)
    tenant = UUID(organization["id"])
    headers = identity.headers(token)
    created = await identity.api.post(
        f"/v1/organizations/{tenant}/scenarios",
        headers=headers,
        json={"title": "Proveedor", "description": "Comprobar reserva y autorización."},
    )
    assert created.status_code == 201
    scenario = created.json()
    published = await identity.api.post(
        f"/v1/organizations/{tenant}/scenarios/{scenario['id']}/publish",
        headers=headers,
        json={"revision": scenario["draft"]["revision"]},
    )
    assert published.status_code == 201
    started = await identity.api.post(
        f"/v1/organizations/{tenant}/simulations",
        headers=headers,
        json={"scenario_version_id": published.json()["id"], "pain_hypothesis": "Hipótesis"},
    )
    assert started.status_code == 201
    simulation_id = UUID(started.json()["id"])
    infrastructure = Infrastructure(Settings())
    assert infrastructure.database is not None and infrastructure.identity is not None
    calls = 0
    analysis_calls = 0
    configured_pool = infrastructure.database.engine.sync_engine.pool
    assert isinstance(configured_pool, QueuePool)
    pool: QueuePool = configured_pool

    class Analyzer:
        async def analyze(
            self, text: str, context: AnalysisContext | None = None
        ) -> TurnObservation:
            nonlocal analysis_calls
            analysis_calls += 1
            assert (
                local_sql(
                    "SELECT count(*) FROM pein.simulation_turn_leases "
                    f"WHERE simulation_id = '{simulation_id}'"
                )
                == "1"
            )
            # Check this workflow's pool, not unrelated API/telemetry transactions.
            assert pool.checkedout() == 0
            if mode == "analysis_fail":
                raise LLMFailure("invalid_analysis")
            return await HybridConversationAnalyzer().analyze(text, context)

    class Provider:
        async def respond(self, context: ProspectContext) -> ProspectPlan:
            nonlocal calls
            calls += 1
            assert (
                local_sql(
                    "SELECT count(*) FROM pein.simulation_turn_leases "
                    f"WHERE simulation_id = '{simulation_id}'"
                )
                == "1"
            )
            assert pool.checkedout() == 0
            foreign_identity = await access.verify(foreign_token)
            async with access.services(foreign_identity) as foreign_services:
                await foreign_services.simulations.set_context(
                    OrganizationContext(
                        foreign_services.user.id,
                        tenant,
                        frozenset(Permission),
                    )
                )
                assert await foreign_services.simulations.get_lease(tenant, simulation_id) is None
            if mode == "fail":
                raise LLMFailure("invalid_plan")
            if mode == "revoke":
                local_sql(f"DELETE FROM auth.sessions WHERE user_id = '{subject}'")
            return ProspectPlan("Adelante.")

    access = SessionAccess(
        infrastructure.database, infrastructure.identity, Provider(), analyzer=Analyzer()
    )
    verified = await access.verify(token)
    command = uuid4()
    try:
        if mode == "success":
            await access.take_turn(
                verified, tenant, simulation_id, command, 1, "¿Cómo gestionáis este proceso?"
            )
            await access.take_turn(
                verified, tenant, simulation_id, command, 1, "¿Cómo gestionáis este proceso?"
            )
        else:
            expected = LLMFailure if mode in {"fail", "analysis_fail"} else AuthenticationRequired
            with pytest.raises(expected):
                await access.take_turn(verified, tenant, simulation_id, command, 1, "Hola")
        assert analysis_calls == 1 and calls == (0 if mode == "analysis_fail" else 1)
        revision = local_sql(f"SELECT revision FROM pein.simulations WHERE id = '{simulation_id}'")
        turns = local_sql(
            f"SELECT count(*) FROM pein.simulation_turns WHERE simulation_id = '{simulation_id}'"
        )
        leases = local_sql(
            "SELECT count(*) FROM pein.simulation_turn_leases "
            f"WHERE simulation_id = '{simulation_id}'"
        )
        assert (revision, turns, leases) == (
            ("2", "2", "0")
            if mode == "success"
            else ("1", "0", "0")
            if mode in {"fail", "analysis_fail"}
            else ("1", "0", "1")
        )
        analysis_rows = local_sql(
            "SELECT count(*) FROM pein.simulation_events "
            f"WHERE simulation_id = '{simulation_id}' AND event_type = 'TurnAnalyzed'"
        )
        assert analysis_rows == ("2" if mode == "success" else "0")
        if mode == "success":
            valid_quotes = local_sql(
                "SELECT count(*) FROM pein.simulation_events event "
                "JOIN pein.simulation_turns turn ON turn.id = event.turn_id "
                f"WHERE event.simulation_id = '{simulation_id}' "
                "AND event.event_type = 'AnalysisEvidence' "
                "AND substring(turn.text FROM (event.details->>'start')::int + 1 "
                "FOR (event.details->>'end')::int - (event.details->>'start')::int) "
                "= event.details->>'quote'"
            )
            assert int(valid_quotes) >= 2
            session_response = await identity.api.get(
                f"/v1/organizations/{tenant}/simulations/{simulation_id}", headers=headers
            )
            assert session_response.status_code == 200
            assert (
                "analysis_metadata" not in session_response.text
                and "AnalysisEvidence" not in session_response.text
            )
    finally:
        await infrastructure.close()
