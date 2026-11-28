"""Real PostgreSQL/RLS persistence; all conversation ports are deterministic fakes."""

import asyncio
import subprocess
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.bootstrap.settings import Settings
from app.coaching.application.service import CoachingService
from app.coaching.domain.engine import intervene
from app.coaching.domain.models import CoachAction, CoachMode, CoachResolution
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.organizations.infrastructure.repository import SqlOrganizations
from app.scenarios.domain.models import Scenario, utc_now
from app.scenarios.infrastructure.repository import SqlScenarios
from app.shared.errors import Conflict
from app.shared.persistence.database import Database
from app.simulations.application.service import PreparedTurn, SimulationRunner
from app.simulations.domain.lineage import effective_replay
from app.simulations.domain.models import (
    BranchStatus,
    Outcome,
    ProspectAct,
    ProspectContext,
    ProspectPlan,
    QuestionKind,
    SimulationReplay,
    SimulationStatus,
    TurnObservation,
    active_elapsed,
)
from app.simulations.infrastructure.fake_llm import FakeLLMAdapter
from app.simulations.infrastructure.repository import SqlSimulations
from tests.local_identity import LocalIdentity, local_sql
from tests.test_scenario_domain import persona, version
from tests.test_simulation_integration import _set_actor
from tests.test_simulation_integration import identity as identity

pytestmark = pytest.mark.integration


def _runner(session: AsyncSession, adapter: FakeLLMAdapter) -> SimulationRunner:
    return SimulationRunner(
        SqlSimulations(session),
        SqlScenarios(session),
        SqlOrganizations(session),
        adapter,
        adapter,
        coach_policy=intervene,
    )


class ScriptedProspect(FakeLLMAdapter):
    async def respond(self, context: ProspectContext) -> ProspectPlan:
        self.received_contexts.append(context)
        if context.conversation[-1].text == "prefix":
            return ProspectPlan(
                "El equipo cambió de oficina recientemente.", reveal_fact_keys=("office_move",)
            )
        if context.conversation[-1].text == "error":
            return ProspectPlan(
                "La certificación caducó hace dos meses.",
                reveal_fact_keys=("expired_certification",),
            )
        return ProspectPlan("Adelante.")


@dataclass
class Practice:
    database: Database
    actor: UUID
    subject: UUID
    tenant: UUID
    simulation_id: UUID
    token: str
    clock: datetime
    adapter: FakeLLMAdapter

    async def replay(self) -> SimulationReplay:
        async with self.database.sessions() as session, session.begin():
            await _set_actor(session, self.actor, self.subject)
            return await _runner(session, self.adapter).replay(
                self.actor, self.tenant, self.simulation_id
            )

    async def turn(self, text: str, adapter: FakeLLMAdapter | None = None) -> SimulationReplay:
        current = (await self.replay()).simulation
        self.clock += timedelta(seconds=2)
        async with self.database.sessions() as session, session.begin():
            await _set_actor(session, self.actor, self.subject)
            await _runner(session, adapter or self.adapter).take_turn(
                self.actor,
                self.tenant,
                self.simulation_id,
                uuid4(),
                current.revision,
                text,
                self.clock,
            )
        return await self.replay()

    async def action(self, action: CoachAction, mode: CoachMode | None = None) -> None:
        current = (await self.replay()).simulation
        async with self.database.sessions() as session, session.begin():
            await _set_actor(session, self.actor, self.subject)
            simulations = SqlSimulations(session)
            await CoachingService(simulations, simulations, SqlOrganizations(session)).act(
                self.actor,
                self.tenant,
                self.simulation_id,
                uuid4(),
                current.revision,
                action,
                self.clock,
                current.coach_intervention_id,
                mode,
            )


@pytest.fixture
async def practice(identity: LocalIdentity) -> AsyncIterator[Practice]:
    token, profile = await identity.account()
    subject = identity.subjects[-1]
    organization = await identity.organization(token)
    actor, tenant = UUID(profile["id"]), UUID(organization["id"])
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    clock = utc_now() - timedelta(seconds=20)
    scenario = Scenario(
        uuid4(), tenant, "Coach persistente", "Escuchar antes de proponer.", actor, clock
    )
    sealed = version(
        organization_id=tenant,
        scenario_id=scenario.id,
        persona_source_id=None,
        persona=replace(persona(), skepticism=0),
        published_by=actor,
    )
    sealed = replace(sealed, difficulty=replace(sealed.difficulty, unlock_threshold=0))
    adapter = ScriptedProspect(
        observations={
            "prefix": TurnObservation(QuestionKind.OPEN, ("office_move",)),
            "error": TurnObservation(
                QuestionKind.OPEN, ("expired_certification",), error_codes=("unsupported_claim",)
            ),
            "next": TurnObservation(QuestionKind.OPEN),
            "pitch": TurnObservation(pitch_attempted=True),
        },
    )
    try:
        async with database.sessions() as session, session.begin():
            await _set_actor(session, actor, subject)
            scenarios = SqlScenarios(session)
            await scenarios.set_context(OrganizationContext(actor, tenant, frozenset(Permission)))
            await scenarios.add_scenario(scenario)
            await scenarios.publish(sealed)
            start = await _runner(session, adapter).start(
                actor, tenant, sealed.id, "Hipótesis", 42, clock, CoachMode.ON
            )
        yield Practice(database, actor, subject, tenant, start.simulation.id, token, clock, adapter)
    finally:
        await database.close()


async def test_pause_is_durable_freezes_deadline_and_rejects_new_turns(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    paused = await practice.turn("pitch")
    assert paused.simulation.status is SimulationStatus.PAUSED_COACH
    assert len(paused.interventions) == 1
    assert active_elapsed(paused.simulation, practice.clock + timedelta(hours=1)) == 2
    with pytest.raises(Conflict):
        await practice.turn("next")
    assert len((await practice.replay()).turns) == 2
    response = await identity.api.get(
        f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}",
        headers=identity.headers(practice.token),
    )
    assert response.status_code == 200, response.text
    public = response.json()
    assert public["status"] == "PAUSED_COACH" and public["coach_intervention"]["quote"] == "pitch"
    assert set(public["coach_intervention"]) == {
        "id",
        "trigger",
        "explanation",
        "recommendation",
        "quote",
        "created_at",
    }
    assert "state_hash" not in response.text and "snapshot_id" not in response.text
    assert (
        local_sql(
            "SELECT count(*) FROM pein.simulation_turn_leases "
            f"WHERE simulation_id = '{practice.simulation_id}'"
        )
        == "0"
    )


async def test_rewind_keeps_audit_and_only_effective_prefix_enters_provider_context(
    practice: Practice,
) -> None:
    prefix = await practice.turn("prefix")
    original = await practice.turn("error")
    assert original.interventions[-1].trigger.value == "UNSUPPORTED_CLAIM"
    assert "expired_certification" in {fact.key for fact in original.simulation.state.known_facts}
    intervention = original.interventions[-1]
    authorized = next(s for s in original.snapshots if s.id == intervention.snapshot_id)
    assert authorized.state == prefix.simulation.state
    await practice.action(CoachAction.REWIND)
    restored = await practice.replay()
    assert restored.simulation.state == authorized.state
    assert restored.simulation.point_of_no_return == authorized.point_of_no_return
    assert restored.simulation.practice_seconds == original.simulation.practice_seconds
    assert restored.simulation.rewind_count == 1
    assert restored.simulation.active_branch_id != original.simulation.active_branch_id
    assert len(restored.turns) == 4 and len(effective_replay(restored).turns) == 2
    assert len(restored.branches) == 2
    assert restored.interventions[-1].resolution is CoachResolution.REWIND
    assert [branch.status for branch in restored.branches].count(BranchStatus.DISCARDED) == 1
    after = await practice.turn("next")
    assert [message.text for message in practice.adapter.received_contexts[-1].conversation] == [
        "prefix",
        "El equipo cambió de oficina recientemente.",
        "next",
    ]
    assert "expired_certification" not in {fact.key for fact in after.simulation.state.known_facts}
    # A second retry inherits the first child and the original confirmed prefix.
    await practice.turn("error")
    await practice.action(CoachAction.REWIND)
    nested = await practice.replay()
    assert len(nested.branches) == 3 and len(nested.turns) == 8
    assert [turn.text for turn in effective_replay(nested).turns] == [
        "prefix",
        "El equipo cambió de oficina recientemente.",
        "next",
        "Adelante.",
    ]
    assert len(effective_replay(nested).discovered_facts) == len(prefix.discovered_facts)
    sequences = [event.sequence for event in nested.events]
    assert sequences == list(range(1, nested.simulation.event_sequence + 1))


@pytest.mark.parametrize("disable", [False, True])
async def test_continue_preserves_state_and_can_disable_coach(
    practice: Practice, disable: bool
) -> None:
    paused = await practice.turn("pitch")
    await practice.action(
        CoachAction.MODE if disable else CoachAction.CONTINUE, CoachMode.OFF if disable else None
    )
    resumed = await practice.replay()
    assert resumed.simulation.state == paused.simulation.state
    assert resumed.simulation.coach_intervention_id is None
    assert resumed.simulation.coach_mode is (CoachMode.OFF if disable else CoachMode.ON)
    assert resumed.simulation.active_branch_id == paused.simulation.active_branch_id
    if disable:
        next_turn = await practice.turn("pitch")
        assert next_turn.simulation.coach_intervention_id is None
        assert len(next_turn.interventions) == 1


@pytest.mark.parametrize("action", [CoachAction.CONTINUE, CoachAction.REWIND])
async def test_terminal_intervention_preserves_loss_or_restores_pre_loss_snapshot(
    practice: Practice,
    action: CoachAction,
) -> None:
    adapter = FakeLLMAdapter(
        observations={"pitch": TurnObservation(pitch_attempted=True)},
        plans=(ProspectPlan("No me interesa.", ProspectAct.HANG_UP),),
    )
    ended = await practice.turn("pitch", adapter)
    assert ended.simulation.status is SimulationStatus.ENDED
    assert ended.simulation.outcome is Outcome.LOST
    assert ended.simulation.coach_intervention_id is not None
    practice.clock += timedelta(minutes=5)
    await practice.action(action)
    final = await practice.replay()
    assert final.simulation.status is (
        SimulationStatus.RUNNING if action is CoachAction.REWIND else SimulationStatus.ENDED
    )
    assert final.simulation.outcome is (None if action is CoachAction.REWIND else Outcome.LOST)
    assert len(final.turns) == 2
    if action is CoachAction.CONTINUE:
        assert final.simulation.excluded_seconds == ended.simulation.excluded_seconds
        assert active_elapsed(final.simulation, practice.clock) == active_elapsed(
            ended.simulation, practice.clock
        )
    if action is CoachAction.REWIND:
        assert any(snapshot.outcome is Outcome.LOST for snapshot in final.snapshots)


async def test_http_actions_are_idempotent_scoped_and_revision_checked(
    practice: Practice,
    identity: LocalIdentity,
) -> None:
    paused = await practice.turn("pitch")
    path = f"/v1/organizations/{practice.tenant}/simulations/{practice.simulation_id}/coach"
    headers = identity.headers(practice.token)
    payload = {
        "command_id": str(uuid4()),
        "expected_revision": paused.simulation.revision,
        "action": "REWIND",
        "intervention_id": str(paused.simulation.coach_intervention_id),
    }
    wrong = await identity.api.post(
        path, headers=headers, json={**payload, "intervention_id": str(uuid4())}
    )
    assert wrong.status_code == 409
    injected = await identity.api.post(
        path, headers=headers, json={**payload, "snapshot_id": str(uuid4())}
    )
    assert injected.status_code == 422
    foreign_token, foreign_profile = await identity.account()
    await identity.organization(foreign_token)
    sdr_token, sdr_profile = await identity.account()
    candidate_token, candidate_profile = await identity.account()
    for profile, role in ((sdr_profile, "SDR"), (candidate_profile, "Candidate")):
        added = await identity.api.post(
            f"/v1/organizations/{practice.tenant}/members",
            headers=headers,
            json={"user_id": profile["id"], "roles": [role]},
        )
        assert added.status_code == 201
    for token in (foreign_token, sdr_token, candidate_token):
        denied = await identity.api.post(path, headers=identity.headers(token), json=payload)
        assert denied.status_code in {403, 404}, denied.text
    first, second = await asyncio.gather(
        identity.api.post(path, headers=headers, json=payload),
        identity.api.post(path, headers=headers, json=payload),
    )
    assert first.status_code == 200, first.text
    assert second.status_code == 200 and second.json() == first.json()
    assert first.json()["turns"] == [] and first.json()["rewind_count"] == 1
    changed = await identity.api.post(path, headers=headers, json={**payload, "action": "CONTINUE"})
    stale = await identity.api.post(
        path, headers=headers, json={**payload, "command_id": str(uuid4())}
    )
    assert changed.status_code == stale.status_code == 409
    audit = await practice.replay()
    assert len(audit.branches) == 2 and len(audit.turns) == 2
    # Direct runtime repository reads cannot expose the private intervention to another member.
    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, UUID(sdr_profile["id"]), identity.subjects[-2])
        context = OrganizationContext(
            UUID(sdr_profile["id"]), practice.tenant, frozenset(Permission)
        )
        repository = SqlSimulations(session)
        await repository.set_context(context)
        assert (
            await repository.get_intervention(
                practice.tenant, practice.simulation_id, paused.interventions[-1].id
            )
            is None
        )
    assert foreign_profile["id"] != sdr_profile["id"]


async def test_coach_action_cannot_race_an_active_provider_lease(practice: Practice) -> None:
    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, practice.actor, practice.subject)
        prepared = await _runner(session, practice.adapter).prepare_turn(
            practice.actor,
            practice.tenant,
            practice.simulation_id,
            uuid4(),
            1,
            "next",
            practice.clock,
        )
    assert isinstance(prepared, PreparedTurn)
    with pytest.raises(Conflict):
        await practice.action(CoachAction.MODE, CoachMode.OFF)
    async with practice.database.sessions() as session, session.begin():
        await _set_actor(session, practice.actor, practice.subject)
        await _runner(session, practice.adapter).abandon_turn(
            practice.actor, prepared.lease, practice.clock + timedelta(seconds=1)
        )
    await practice.action(CoachAction.MODE, CoachMode.OFF)
    assert (await practice.replay()).simulation.coach_mode is CoachMode.OFF


async def test_natural_unverified_claim_triggers_without_internal_error_tags(
    practice: Practice,
) -> None:
    replay = await practice.turn("Te confirmo que la certificación está vigente.")
    assert dict(replay.events[0].details)["coach_mode"] == "ON"
    assert replay.interventions[-1].trigger.value == "UNSUPPORTED_CLAIM"
    assert replay.simulation.status is SimulationStatus.PAUSED_COACH


async def test_coaching_database_constraints_privileges_and_lineage_guard(
    practice: Practice,
) -> None:
    paused = await practice.turn("pitch")
    intervention = paused.interventions[-1]
    assert (
        local_sql("""SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'pein' AND c.relname IN ('coach_interventions','coaching_commands')
        AND c.relrowsecurity AND c.relforcerowsecurity""")
        == "2"
    )
    for role in ("anon", "authenticated", "service_role"):
        for table in ("coach_interventions", "coaching_commands"):
            assert (
                local_sql(f"SELECT has_table_privilege('{role}', 'pein.{table}', 'SELECT')") == "f"
            )
    for table, operation in (
        ("coaching_commands", "UPDATE"),
        ("coaching_commands", "DELETE"),
        ("coach_interventions", "DELETE"),
    ):
        assert (
            local_sql(f"SELECT has_table_privilege('pein_runtime','pein.{table}','{operation}')")
            == "f"
        )
    assert (
        local_sql(
            "SELECT has_column_privilege('pein_runtime','pein.coach_interventions',"
            "'explanation','UPDATE')"
        )
        == "f"
    )
    for mutation in (
        f"UPDATE pein.coach_interventions SET resolution = 'REWIND' WHERE id = '{intervention.id}'",
        f"UPDATE pein.coach_interventions SET snapshot_id = '{uuid4()}' "
        f"WHERE id = '{intervention.id}'",
        "UPDATE pein.simulations SET coach_intervention_id = NULL "
        f"WHERE id = '{practice.simulation_id}'",
        "INSERT INTO pein.simulation_branches (id,organization_id,simulation_id,status,created_at,"
        "parent_branch_id,fork_snapshot_id,inherited_turn_index,inherited_event_sequence) VALUES "
        f"('{uuid4()}','{practice.tenant}','{practice.simulation_id}','DISCARDED',now(),"
        f"'{paused.simulation.active_branch_id}','{intervention.snapshot_id}',0,1)",
    ):
        with pytest.raises(subprocess.CalledProcessError):
            local_sql("BEGIN; " + mutation + "; COMMIT;")
    assert (await practice.replay()).simulation == paused.simulation
