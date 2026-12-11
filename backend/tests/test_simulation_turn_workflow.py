import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from typing import cast
from uuid import UUID, uuid4

import pytest

from app.ai.application.contracts import LLMFailure
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import Membership
from app.organizations.domain.roles import Role
from app.prospects.domain.models import PersonaProfile
from app.scenarios.application.ports import ScenarioRepository
from app.scenarios.domain.models import Scenario, ScenarioVersion
from app.shared.errors import AccessDenied, Conflict
from app.simulations.application.ports import SimulationRepository
from app.simulations.application.service import (
    ConfirmedVoiceContext,
    PreparedTurn,
    SimulationRunner,
)
from app.simulations.application.turn_workflow import SimulationTurnWorkflow, TurnSession
from app.simulations.domain.models import (
    AnalysisContext,
    ProspectContext,
    ProspectPlan,
    QuestionKind,
    SimulationReplay,
    SimulationStatus,
    TurnObservation,
    active_elapsed,
)
from app.simulations.infrastructure.fake_llm import FakeLLMAdapter
from tests.test_scenario_domain import NOW, persona, version
from tests.test_simulation_application import (
    MemoryOrganizations,
    MemoryScenarios,
    MemorySimulations,
)


class Fixture:
    def __init__(self, profile: PersonaProfile | None = None) -> None:
        self.actor, self.tenant = uuid4(), uuid4()
        self.sealed = version(
            organization_id=self.tenant, scenario_id=uuid4(), persona=profile or persona()
        )
        scenario = Scenario(
            self.sealed.scenario_id, self.tenant, "Práctica", "Objetivo", self.actor, NOW
        )
        membership = Membership(
            uuid4(), self.tenant, self.actor, "SDR", frozenset({Role.SDR}), True
        )
        self.organizations = MemoryOrganizations(membership)
        self.simulations = MemorySimulations()
        fake = FakeLLMAdapter()
        self.runner = SimulationRunner(
            cast(SimulationRepository, self.simulations),
            cast(ScenarioRepository, MemoryScenarios(scenario, self.sealed)),
            cast(OrganizationRepository, self.organizations),
            fake,
            fake,
        )
        self.in_transaction = False
        self.transactions = 0
        self.now = NOW

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[TurnSession]:
        self.in_transaction = True
        self.transactions += 1
        try:
            yield TurnSession(self.actor, self.runner)
        finally:
            self.in_transaction = False


async def test_live_handoff_checks_membership_again_after_the_organization_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )
    _, lease = await fixture.runner.begin_live_voice_wait(
        fixture.actor, fixture.tenant, start.simulation.id, 1, NOW, 20
    )
    assert lease is not None

    async def lock_organization(organization: UUID) -> None:
        assert organization == fixture.tenant
        fixture.organizations.membership = replace(
            fixture.organizations.membership, roles=frozenset({Role.CANDIDATE})
        )

    monkeypatch.setattr(fixture.organizations, "lock_organization", lock_organization)
    with pytest.raises(AccessDenied):
        await fixture.runner.finish_live_voice_wait(fixture.actor, lease, NOW, None)
    assert fixture.simulations.lease == lease


async def test_live_handoff_does_not_consume_a_replaced_pause() -> None:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )
    _, lease = await fixture.runner.begin_live_voice_wait(
        fixture.actor, fixture.tenant, start.simulation.id, 1, NOW, 20
    )
    assert lease is not None
    replacement = replace(lease, id=uuid4())
    fixture.simulations.lease = replacement

    with pytest.raises(Conflict, match="La llamada ha cambiado"):
        await fixture.runner.finish_live_voice_wait(fixture.actor, lease, NOW, None)
    assert fixture.simulations.lease == replacement


async def test_provider_runs_outside_transactions_and_latency_is_excluded() -> None:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )

    class Provider:
        calls = 0

        async def respond(self, context: ProspectContext) -> ProspectPlan:
            self.calls += 1
            assert not fixture.in_transaction
            fixture.now += timedelta(seconds=5)
            return ProspectPlan("Adelante.")

    provider = Provider()

    class Analyzer:
        calls = 0

        async def analyze(
            self, text: str, context: AnalysisContext | None = None
        ) -> TurnObservation:
            self.calls += 1
            assert not fixture.in_transaction
            fixture.now += timedelta(seconds=2)
            return TurnObservation()

    analyzer = Analyzer()
    workflow = SimulationTurnWorkflow(provider, analyzer=analyzer)
    command = uuid4()
    first = await workflow.take_turn(
        fixture.transaction,
        fixture.tenant,
        start.simulation.id,
        command,
        1,
        "hola",
        lambda: fixture.now,
    )
    duplicate = await workflow.take_turn(
        fixture.transaction,
        fixture.tenant,
        start.simulation.id,
        command,
        1,
        "hola",
        lambda: fixture.now,
    )
    assert first == duplicate and provider.calls == analyzer.calls == 1
    assert fixture.simulations.current is not None
    assert fixture.simulations.current.excluded_seconds == 7
    assert active_elapsed(fixture.simulations.current, fixture.now + timedelta(seconds=3)) == 3
    assert fixture.simulations.lease is None


async def test_provider_failure_does_not_advance_or_persist_a_turn_and_releases_reservation() -> (
    None
):
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )

    class Provider:
        async def respond(self, context: ProspectContext) -> ProspectPlan:
            fixture.now += timedelta(seconds=4)
            raise LLMFailure("invalid_plan")

    workflow = SimulationTurnWorkflow(Provider())
    with pytest.raises(LLMFailure):
        await workflow.take_turn(
            fixture.transaction,
            fixture.tenant,
            start.simulation.id,
            uuid4(),
            1,
            "hola",
            lambda: fixture.now,
        )
    current = fixture.simulations.current
    assert current is not None and current.revision == 1 and current.turn_index == 0
    assert current.state == start.simulation.state
    assert current.excluded_seconds == 4
    assert fixture.simulations.lease is None and fixture.simulations.commands == {}


async def test_interrupted_delivery_keeps_sdr_and_never_awards_the_unheard_fact() -> None:
    fixture = Fixture(replace(persona(), skepticism=0))
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )

    class Provider:
        async def respond(self, context: ProspectContext) -> ProspectPlan:
            fact = next(
                item for item in context.available_facts if item.key == "expired_certification"
            )
            return ProspectPlan(fact.description, reveal_fact_keys=(fact.key,))

    class Analyzer:
        async def analyze(
            self, text: str, context: AnalysisContext | None = None
        ) -> TurnObservation:
            return TurnObservation(QuestionKind.OPEN, ("expired_certification",))

    spoken: list[str] = []

    async def cut(text: str) -> bool:
        assert not fixture.in_transaction and len(fixture.simulations.commands) == 0
        spoken.append(text)
        return False

    workflow = SimulationTurnWorkflow(Provider(), analyzer=Analyzer())
    command = uuid4()
    request = (
        fixture.transaction,
        fixture.tenant,
        start.simulation.id,
        command,
        1,
        "Hola",
        lambda: fixture.now,
    )
    result = await workflow.take_turn(*request, deliver=cut)
    assert await workflow.take_turn(*request, deliver=cut) == result
    replay = await fixture.simulations.replay(fixture.tenant, start.simulation.id)
    assert replay is not None
    assert result.prospect_text == "" and result.revision == 2
    assert replay.simulation.turn_index == 1
    assert all(fact.key != "expired_certification" for fact in replay.simulation.state.known_facts)
    assert len(spoken) == 1


async def test_concurrent_request_is_reserved_and_expired_reservation_is_recoverable() -> None:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )
    command = uuid4()
    first = await fixture.runner.prepare_turn(
        fixture.actor,
        fixture.tenant,
        start.simulation.id,
        command,
        1,
        "hola",
        NOW,
        20,
    )
    assert isinstance(first, PreparedTurn)
    with pytest.raises(Conflict, match="turno en proceso"):
        await fixture.runner.prepare_turn(
            fixture.actor,
            fixture.tenant,
            start.simulation.id,
            uuid4(),
            1,
            "otro",
            NOW,
        )
    recovered = await fixture.runner.prepare_turn(
        fixture.actor,
        fixture.tenant,
        start.simulation.id,
        command,
        1,
        "hola",
        NOW + timedelta(seconds=21),
    )
    assert isinstance(recovered, PreparedTurn) and recovered.lease.id != first.lease.id
    with pytest.raises(Conflict, match="caducado"):
        await fixture.runner.accept_turn(
            fixture.actor, first, ProspectPlan("Tarde."), NOW + timedelta(seconds=21)
        )
    assert fixture.simulations.current is not None
    assert fixture.simulations.current.excluded_seconds == 20
    assert fixture.simulations.current.revision == 1


async def test_manual_end_cancels_pending_lease_and_late_result_cannot_restore_running_state() -> (
    None
):
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )
    prepared = await fixture.runner.prepare_turn(
        fixture.actor,
        fixture.tenant,
        start.simulation.id,
        uuid4(),
        1,
        "hola",
        NOW,
    )
    assert isinstance(prepared, PreparedTurn)
    await fixture.runner.end(
        fixture.actor, fixture.tenant, start.simulation.id, 1, NOW + timedelta(seconds=3)
    )
    with pytest.raises(Conflict):
        await fixture.runner.accept_turn(
            fixture.actor, prepared, ProspectPlan("Tarde."), NOW + timedelta(seconds=4)
        )
    assert fixture.simulations.current is not None
    assert fixture.simulations.current.status is SimulationStatus.ENDED
    assert fixture.simulations.current.turn_index == 0
    assert fixture.simulations.current.excluded_seconds == 3


async def test_workflow_timeout_is_safe_and_leaves_revision_unchanged() -> None:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )

    class Provider:
        async def respond(self, context: ProspectContext) -> ProspectPlan:
            await asyncio.sleep(1)
            return ProspectPlan("Tarde.")

    workflow = SimulationTurnWorkflow(Provider(), 0.01)
    with pytest.raises(LLMFailure) as failure:
        await workflow.take_turn(
            fixture.transaction,
            fixture.tenant,
            start.simulation.id,
            uuid4(),
            1,
            "hola",
            lambda: fixture.now,
        )
    assert failure.value.code == "timeout"
    assert fixture.simulations.current is not None and fixture.simulations.current.revision == 1
    assert fixture.simulations.lease is None


async def test_expired_call_does_not_spend_a_provider_request() -> None:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )
    limit = fixture.sealed.difficulty.time_limit_seconds
    assert limit is not None

    class Provider:
        async def respond(self, context: ProspectContext) -> ProspectPlan:
            pytest.fail("Expired call must not request a model response")

    result = await SimulationTurnWorkflow(Provider()).take_turn(
        fixture.transaction,
        fixture.tenant,
        start.simulation.id,
        uuid4(),
        1,
        "Hola",
        lambda: NOW + timedelta(seconds=limit),
    )
    assert result.status is SimulationStatus.ENDED


async def test_failed_analysis_never_calls_the_prospect_or_confirms_a_turn() -> None:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )

    class Analyzer:
        async def analyze(
            self, text: str, context: AnalysisContext | None = None
        ) -> TurnObservation:
            assert not fixture.in_transaction
            raise LLMFailure("invalid_analysis")

    class Provider:
        async def respond(self, context: ProspectContext) -> ProspectPlan:
            pytest.fail("Invalid analysis must not request a prospect reply")

    with pytest.raises(LLMFailure) as failure:
        await SimulationTurnWorkflow(Provider(), analyzer=Analyzer()).take_turn(
            fixture.transaction,
            fixture.tenant,
            start.simulation.id,
            uuid4(),
            1,
            "Hola",
            lambda: NOW,
        )
    assert failure.value.code == "invalid_analysis"
    assert fixture.simulations.current is not None and fixture.simulations.current.revision == 1
    assert fixture.simulations.lease is None and not fixture.simulations.commands


@pytest.mark.parametrize(
    "mismatch",
    [
        None,
        "organization_id",
        "participant_membership_id",
        "active_branch_id",
        "scenario_version_id",
        "revision",
        "event_sequence",
    ],
)
async def test_live_turn_reuses_only_matching_confirmed_history(
    monkeypatch: pytest.MonkeyPatch,
    mismatch: str | None,
) -> None:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )
    simulation_id = start.simulation.id
    first = await fixture.runner.prepare_turn(
        fixture.actor, fixture.tenant, simulation_id, uuid4(), 1, "Turno confirmado", NOW
    )
    assert isinstance(first, PreparedTurn)
    receipt = await fixture.runner.accept_turn(
        fixture.actor, first, ProspectPlan("De acuerdo."), NOW
    )
    confirmed = await fixture.runner.replay(fixture.actor, fixture.tenant, simulation_id)
    confirmed = replace(confirmed, turns=(first.pending.sdr_turn,))
    if mismatch is not None:
        state = confirmed.simulation
        different_states = {
            "organization_id": replace(state, organization_id=uuid4()),
            "participant_membership_id": replace(state, participant_membership_id=uuid4()),
            "active_branch_id": replace(state, active_branch_id=uuid4()),
            "scenario_version_id": replace(state, scenario_version_id=uuid4()),
            "revision": replace(state, revision=99),
            "event_sequence": replace(state, event_sequence=99),
        }
        confirmed = replace(confirmed, simulation=different_states[mismatch])

    history_reads = 0
    published_reads = 0
    read_replay = fixture.simulations.replay
    read_version = MemoryScenarios.get_version

    async def count_replay(organization: UUID, simulation: UUID) -> SimulationReplay | None:
        nonlocal history_reads
        history_reads += 1
        return await read_replay(organization, simulation)

    async def count_version(
        self: MemoryScenarios, organization: UUID, version_id: UUID
    ) -> ScenarioVersion | None:
        nonlocal published_reads
        published_reads += 1
        return await read_version(self, organization, version_id)

    monkeypatch.setattr(fixture.simulations, "replay", count_replay)
    monkeypatch.setattr(MemoryScenarios, "get_version", count_version)
    second = await fixture.runner.prepare_turn(
        fixture.actor,
        fixture.tenant,
        simulation_id,
        uuid4(),
        receipt.revision,
        "Segunda pregunta",
        NOW,
        continuous_voice=True,
        confirmed_voice=ConfirmedVoiceContext(confirmed, fixture.sealed),
    )
    assert isinstance(second, PreparedTurn)
    assert history_reads == published_reads == int(mismatch is not None)
    assert tuple(message.text for message in second.pending.prospect_context.conversation) == (
        ("Turno confirmado", "Segunda pregunta") if mismatch is None else ("Segunda pregunta",)
    )
