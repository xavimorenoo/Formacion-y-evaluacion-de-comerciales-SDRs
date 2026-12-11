from dataclasses import replace
from datetime import datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

import pytest

from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import Membership, OrganizationContext
from app.organizations.domain.roles import ROLE_PERMISSIONS, Role
from app.scenarios.application.ports import ScenarioRepository
from app.scenarios.domain.models import (
    DifficultyPreset,
    DifficultySettings,
    Scenario,
    ScenarioVersion,
)
from app.shared.errors import Conflict
from app.simulations.application.ports import SimulationRepository
from app.simulations.application.service import SimulationRunner
from app.simulations.domain.models import (
    CommandStatus,
    LossReason,
    Outcome,
    PainSpeaker,
    ProspectAct,
    ProspectPlan,
    QuestionKind,
    Simulation,
    SimulationEnd,
    SimulationReplay,
    SimulationStart,
    SimulationStatus,
    SimulationStep,
    StoredCommand,
    TurnLease,
    TurnObservation,
    TurnReceipt,
)
from app.simulations.infrastructure.fake_llm import FakeLLMAdapter
from tests.test_scenario_domain import NOW, persona, version


class MemoryOrganizations:
    def __init__(self, membership: Membership) -> None:
        self.membership = membership
        self.audit_actions: list[str] = []

    async def own_membership(self, user_id: UUID, organization_id: UUID) -> Membership | None:
        if (
            user_id == self.membership.user_id
            and organization_id == self.membership.organization_id
        ):
            return self.membership
        return None

    async def set_context(self, context: OrganizationContext) -> None:
        pass

    async def lock_organization(self, organization_id: UUID) -> None:
        pass

    async def audit(
        self, organization_id: UUID, actor_id: UUID, action: str, target_id: UUID
    ) -> None:
        self.audit_actions.append(action)


class MemoryScenarios:
    def __init__(self, scenario: Scenario, sealed: ScenarioVersion) -> None:
        self.scenario = scenario
        self.sealed = sealed

    async def set_context(self, context: OrganizationContext) -> None:
        pass

    async def get_version(self, organization_id: UUID, version_id: UUID) -> ScenarioVersion | None:
        if organization_id == self.sealed.organization_id and version_id == self.sealed.id:
            return self.sealed
        return None

    async def get_scenario(self, organization_id: UUID, scenario_id: UUID) -> Scenario | None:
        if organization_id == self.scenario.organization_id and scenario_id == self.scenario.id:
            return self.scenario
        return None


class MemorySimulations:
    def __init__(self) -> None:
        self.current: Simulation | None = None
        self.commands: dict[UUID, StoredCommand] = {}
        self.lease: TurnLease | None = None

    async def set_context(self, context: OrganizationContext) -> None:
        pass

    async def add_start(self, start: SimulationStart) -> None:
        self.current = start.simulation

    async def get(
        self, organization_id: UUID, simulation_id: UUID, *, for_update: bool = False
    ) -> Simulation | None:
        if (
            self.current is not None
            and self.current.organization_id == organization_id
            and self.current.id == simulation_id
        ):
            return replace(
                self.current,
                clock_paused_at=self.lease.started_at if self.lease else None,
                clock_pause_until=self.lease.expires_at if self.lease else None,
            )
        return None

    async def get_command(
        self, organization_id: UUID, simulation_id: UUID, client_command_id: UUID
    ) -> StoredCommand | None:
        return self.commands.get(client_command_id)

    async def get_lease(self, organization_id: UUID, simulation_id: UUID) -> TurnLease | None:
        return self.lease

    async def reserve_turn(self, lease: TurnLease) -> None:
        if self.lease is not None:
            raise Conflict("Already reserved")
        self.lease = lease

    async def release_turn(self, lease: TurnLease, now: datetime) -> None:
        if self.lease is not None and self.lease.id == lease.id and self.current is not None:
            self.current = replace(
                self.current,
                excluded_seconds=self.current.excluded_seconds
                + max(0, (min(now, lease.expires_at) - lease.started_at).total_seconds()),
            )
            self.lease = None

    async def save_step(
        self,
        step: SimulationStep,
        client_command_id: UUID,
        input_hash: str,
        expected_revision: int,
        sdr_text: str,
        receipt: TurnReceipt,
        completed_at: datetime,
    ) -> None:
        if self.current is None or self.current.revision != expected_revision:
            raise Conflict
        self.current = step.simulation
        self.commands[client_command_id] = StoredCommand(
            client_command_id, input_hash, CommandStatus.COMPLETED, receipt
        )

    async def save_end(self, ending: SimulationEnd, expected_revision: int) -> None:
        if self.current is None or self.current.revision != expected_revision:
            raise Conflict
        self.current = ending.simulation

    async def replay(self, organization_id: UUID, simulation_id: UUID) -> SimulationReplay | None:
        if (
            self.current is not None
            and self.current.organization_id == organization_id
            and self.current.id == simulation_id
        ):
            return SimulationReplay(self.current, (), (), (), ())
        return None


async def test_runner_completes_a_qualified_call_with_fake_agents_and_is_idempotent() -> None:
    actor = uuid4()
    tenant = uuid4()
    membership = Membership(uuid4(), tenant, actor, "SDR de prueba", frozenset({Role.SDR}), True)
    sealed = version(
        organization_id=tenant,
        scenario_id=uuid4(),
        persona=replace(persona(), skepticism=0),
    )
    scenario = Scenario(
        sealed.scenario_id,
        tenant,
        "Práctica determinista",
        "Prueba completa sin proveedor real.",
        actor,
        NOW,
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
            ProspectPlan("Caducó.", reveal_fact_keys=("expired_certification",)),
            ProspectPlan("Perdimos un contrato.", reveal_fact_keys=("lost_contract",)),
            ProspectPlan("Agendemos.", ProspectAct.ACCEPT_MEETING),
        ),
    )
    organizations = MemoryOrganizations(membership)
    scenarios = MemoryScenarios(scenario, sealed)
    simulations = MemorySimulations()
    runner = SimulationRunner(
        cast(SimulationRepository, simulations),
        cast(ScenarioRepository, scenarios),
        cast(OrganizationRepository, organizations),
        adapter,
        adapter,
    )
    started = await runner.start(actor, tenant, sealed.id, "Impacto por certificación", 22, NOW)
    first_id = uuid4()
    first = await runner.take_turn(
        actor, tenant, started.simulation.id, first_id, 1, "problema", NOW
    )
    duplicate = await runner.take_turn(
        actor, tenant, started.simulation.id, first_id, 1, "problema", NOW
    )
    assert duplicate == first
    assert len(adapter.received_contexts) == 1
    second = await runner.take_turn(
        actor, tenant, started.simulation.id, uuid4(), 2, "impacto", NOW
    )
    final = await runner.take_turn(actor, tenant, started.simulation.id, uuid4(), 3, "reunion", NOW)
    assert second.revision == 3
    assert final.outcome is Outcome.QUALIFIED_MEETING_BOOKED
    assert organizations.audit_actions == ["simulation.started", "simulation.ended"]


async def test_runner_rejects_reusing_a_command_id_with_another_payload() -> None:
    actor = uuid4()
    tenant = uuid4()
    membership = Membership(uuid4(), tenant, actor, "SDR", frozenset({Role.SDR}), True)
    sealed = version(organization_id=tenant, scenario_id=uuid4())
    scenario = Scenario(sealed.scenario_id, tenant, "Escenario", "Objetivo.", actor, NOW)
    adapter = FakeLLMAdapter(plans=(ProspectPlan("Adelante."),))
    simulations = MemorySimulations()
    runner = SimulationRunner(
        cast(SimulationRepository, simulations),
        cast(ScenarioRepository, MemoryScenarios(scenario, sealed)),
        cast(OrganizationRepository, MemoryOrganizations(membership)),
        adapter,
        adapter,
    )
    started = await runner.start(actor, tenant, sealed.id, "", 1, NOW)
    command = uuid4()
    await runner.take_turn(actor, tenant, started.simulation.id, command, 1, "hola", NOW)
    with pytest.raises(Conflict, match="otro contenido"):
        await runner.take_turn(actor, tenant, started.simulation.id, command, 1, "adiós", NOW)


async def test_runner_ends_a_call_idempotently_and_audits_once() -> None:
    actor = uuid4()
    tenant = uuid4()
    membership = Membership(uuid4(), tenant, actor, "SDR", frozenset({Role.SDR}), True)
    sealed = version(organization_id=tenant, scenario_id=uuid4())
    scenario = Scenario(sealed.scenario_id, tenant, "Escenario", "Objetivo.", actor, NOW)
    adapter = FakeLLMAdapter()
    simulations = MemorySimulations()
    organizations = MemoryOrganizations(membership)
    runner = SimulationRunner(
        cast(SimulationRepository, simulations),
        cast(ScenarioRepository, MemoryScenarios(scenario, sealed)),
        cast(OrganizationRepository, organizations),
        adapter,
        adapter,
    )
    started = await runner.start(actor, tenant, sealed.id, "Hipótesis", 1, NOW)
    first = await runner.end(actor, tenant, started.simulation.id, 1, NOW)
    repeated = await runner.end(actor, tenant, started.simulation.id, 1, NOW)
    assert first.simulation.outcome is Outcome.INCOMPLETE
    assert repeated.simulation == first.simulation
    assert organizations.audit_actions == ["simulation.started", "simulation.ended"]


async def test_runner_enforces_the_time_limit_from_the_server_clock() -> None:
    actor = uuid4()
    tenant = uuid4()
    membership = Membership(uuid4(), tenant, actor, "SDR", frozenset({Role.SDR}), True)
    difficulty = replace(
        DifficultySettings.from_preset(DifficultyPreset.MEDIUM),
        time_limit_seconds=180,
    )
    sealed = version(
        organization_id=tenant,
        scenario_id=uuid4(),
        difficulty=difficulty,
    )
    scenario = Scenario(sealed.scenario_id, tenant, "Escenario", "Objetivo.", actor, NOW)
    adapter = FakeLLMAdapter(plans=(ProspectPlan("No debería responder."),))
    simulations = MemorySimulations()
    organizations = MemoryOrganizations(membership)
    runner = SimulationRunner(
        cast(SimulationRepository, simulations),
        cast(ScenarioRepository, MemoryScenarios(scenario, sealed)),
        cast(OrganizationRepository, organizations),
        adapter,
        adapter,
    )
    started = await runner.start(actor, tenant, sealed.id, "Hipótesis", 1, NOW)

    result = await runner.take_turn(
        actor,
        tenant,
        started.simulation.id,
        uuid4(),
        1,
        "¿Seguimos?",
        NOW + timedelta(seconds=180),
    )

    assert result.status is SimulationStatus.ENDED
    assert result.outcome is Outcome.LOST
    assert result.loss_reason is LossReason.TIME_EXPIRED
    assert simulations.current is not None
    assert simulations.current.state.active_seconds == 180
    assert organizations.audit_actions == ["simulation.started", "simulation.ended"]


async def test_runner_closes_an_idle_call_at_its_deadline_only_once() -> None:
    actor = uuid4()
    tenant = uuid4()
    membership = Membership(uuid4(), tenant, actor, "SDR", frozenset({Role.SDR}), True)
    difficulty = replace(
        DifficultySettings.from_preset(DifficultyPreset.MEDIUM),
        time_limit_seconds=180,
    )
    sealed = version(organization_id=tenant, scenario_id=uuid4(), difficulty=difficulty)
    scenario = Scenario(sealed.scenario_id, tenant, "Escenario", "Objetivo.", actor, NOW)
    simulations = MemorySimulations()
    organizations = MemoryOrganizations(membership)
    adapter = FakeLLMAdapter()
    runner = SimulationRunner(
        cast(SimulationRepository, simulations),
        cast(ScenarioRepository, MemoryScenarios(scenario, sealed)),
        cast(OrganizationRepository, organizations),
        adapter,
        adapter,
    )
    started = await runner.start(actor, tenant, sealed.id, "Hipótesis", 1, NOW)
    simulation_id = started.simulation.id

    before = await runner.expire_due(actor, tenant, simulation_id, NOW + timedelta(seconds=179))
    expired = await runner.expire_due(actor, tenant, simulation_id, NOW + timedelta(seconds=180))
    repeated = await runner.expire_due(actor, tenant, simulation_id, NOW + timedelta(seconds=181))

    assert before.simulation.status is SimulationStatus.RUNNING
    assert expired.simulation.status is SimulationStatus.ENDED
    assert expired.simulation.outcome is Outcome.LOST
    assert expired.simulation.loss_reason is LossReason.TIME_EXPIRED
    assert expired.simulation.state.active_seconds == 180
    assert expired.simulation.revision == 2
    assert repeated.simulation == expired.simulation
    assert organizations.audit_actions == ["simulation.started", "simulation.ended"]


def test_staff_role_has_practice_and_own_replay_capabilities() -> None:
    codes = {item.value for item in ROLE_PERMISSIONS[Role.SDR]}
    assert {"simulation.practice", "simulation.read_own"} <= codes
    assert not {
        "simulation.practice",
        "simulation.read_own",
    } & {item.value for item in ROLE_PERMISSIONS[Role.CANDIDATE]}
