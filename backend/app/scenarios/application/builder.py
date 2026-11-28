"""Use cases for editable drafts and explicit scenario publication."""

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID, uuid4

from app.organizations.application.organizations import OrganizationAccess
from app.organizations.application.ports import OrganizationRepository
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.prospects.domain.models import PersonaProfile
from app.scenarios.application.ports import ScenarioRepository
from app.scenarios.domain.generation import GenerationMetadata
from app.scenarios.domain.models import (
    DifficultySettings,
    FactDependency,
    PublicBrief,
    Scenario,
    ScenarioDraft,
    ScenarioFact,
    ScenarioObjection,
    ScenarioOverview,
    ScenarioVersion,
    ScenarioVersionSummary,
    starter_draft,
)
from app.shared.errors import Conflict, InvalidInput, ResourceNotFound


@dataclass(frozen=True, slots=True)
class DraftChanges:
    title: str
    description: str
    public_brief: PublicBrief
    persona: PersonaProfile
    persona_source_id: UUID | None
    difficulty: DifficultySettings
    facts: tuple[ScenarioFact, ...]
    dependencies: tuple[FactDependency, ...]
    objections: tuple[ScenarioObjection, ...]


@dataclass(frozen=True, slots=True)
class ScenarioCatalog:
    scenarios: tuple[ScenarioOverview, ...]
    permissions: frozenset[Permission]


@dataclass(frozen=True, slots=True)
class ScenarioBuilderDetail:
    scenario: Scenario
    draft: ScenarioDraft
    versions: tuple[ScenarioVersionSummary, ...]
    permissions: frozenset[Permission]


class ScenarioBuilder:
    def __init__(
        self,
        scenarios: ScenarioRepository,
        organizations: OrganizationRepository,
    ) -> None:
        self._scenarios = scenarios
        self._organizations = organizations
        self._access = OrganizationAccess(organizations)

    async def catalog(self, actor: UUID, organization_id: UUID) -> ScenarioCatalog:
        context = await self._authorize(actor, organization_id, Permission.SCENARIO_READ)
        return ScenarioCatalog(
            tuple(await self._scenarios.list_overviews(organization_id)), context.permissions
        )

    async def create(
        self,
        actor: UUID,
        organization_id: UUID,
        title: str,
        description: str,
        now: datetime,
    ) -> ScenarioBuilderDetail:
        context = await self._authorize(actor, organization_id, Permission.SCENARIO_MANAGE)
        scenario = Scenario(uuid4(), organization_id, title, description, actor, now)
        draft = starter_draft(scenario, actor, now)
        await self._scenarios.add_scenario(scenario)
        await self._scenarios.add_draft(draft)
        await self._organizations.audit(organization_id, actor, "scenario.created", scenario.id)
        return ScenarioBuilderDetail(scenario, draft, (), context.permissions)

    async def detail(
        self, actor: UUID, organization_id: UUID, scenario_id: UUID
    ) -> ScenarioBuilderDetail:
        context = await self._authorize(actor, organization_id, Permission.SCENARIO_MANAGE)
        scenario = await self._required_scenario(organization_id, scenario_id)
        draft = await self._scenarios.get_draft(organization_id, scenario_id)
        if draft is None:
            raise ResourceNotFound("El borrador del escenario no está disponible.")
        versions = await self._scenarios.list_versions(organization_id, scenario_id)
        return ScenarioBuilderDetail(scenario, draft, tuple(versions), context.permissions)

    async def create_generated(
        self,
        actor: UUID,
        organization_id: UUID,
        changes: DraftChanges,
        generation: GenerationMetadata,
        now: datetime,
    ) -> ScenarioBuilderDetail:
        context = await self._authorize(actor, organization_id, Permission.SCENARIO_MANAGE)
        scenario = Scenario(
            uuid4(), organization_id, changes.title, changes.description, actor, now
        )
        draft = ScenarioDraft(
            scenario.id,
            organization_id,
            changes.title,
            changes.description,
            changes.public_brief,
            changes.persona,
            changes.persona_source_id,
            changes.difficulty,
            changes.facts,
            changes.dependencies,
            changes.objections,
            1,
            actor,
            now,
            generation,
        )
        if draft.validation_issues:
            raise InvalidInput(" ".join(draft.validation_issues))
        await self._scenarios.add_scenario(scenario)
        await self._scenarios.add_draft(draft)
        await self._organizations.audit(
            organization_id, actor, "scenario.generated_draft_created", scenario.id
        )
        return ScenarioBuilderDetail(scenario, draft, (), context.permissions)

    async def save(
        self,
        actor: UUID,
        organization_id: UUID,
        scenario_id: UUID,
        expected_revision: int,
        changes: DraftChanges,
        now: datetime,
    ) -> ScenarioBuilderDetail:
        context = await self._authorize(actor, organization_id, Permission.SCENARIO_MANAGE)
        scenario = await self._required_scenario(organization_id, scenario_id)
        if scenario.archived_at is not None:
            raise Conflict("Restaura el escenario antes de editar su borrador.")
        current = await self._scenarios.get_draft(organization_id, scenario_id)
        if current is None:
            raise ResourceNotFound("El borrador del escenario no está disponible.")
        draft = ScenarioDraft(
            scenario_id=scenario_id,
            organization_id=organization_id,
            title=changes.title,
            description=changes.description,
            public_brief=changes.public_brief,
            persona=changes.persona,
            persona_source_id=changes.persona_source_id,
            difficulty=changes.difficulty,
            facts=changes.facts,
            dependencies=changes.dependencies,
            objections=changes.objections,
            revision=expected_revision + 1,
            updated_by=actor,
            updated_at=now,
            generation=current.generation,
        )
        await self._scenarios.save_draft(draft, expected_revision)
        await self._organizations.audit(organization_id, actor, "scenario.draft_saved", scenario_id)
        updated = replace(scenario, title=draft.title, description=draft.description)
        versions = await self._scenarios.list_versions(organization_id, scenario_id)
        return ScenarioBuilderDetail(updated, draft, tuple(versions), context.permissions)

    async def publish(
        self,
        actor: UUID,
        organization_id: UUID,
        scenario_id: UUID,
        expected_revision: int,
        now: datetime,
        *,
        reviewed_generation: bool = False,
    ) -> ScenarioVersion:
        await self._authorize(actor, organization_id, Permission.SCENARIO_PUBLISH)
        await self._scenarios.lock_scenario(organization_id, scenario_id)
        scenario = await self._required_scenario(organization_id, scenario_id)
        if scenario.archived_at is not None:
            raise Conflict("Restaura el escenario antes de publicar una versión.")
        draft = await self._scenarios.get_draft(organization_id, scenario_id)
        if draft is None:
            raise ResourceNotFound("El borrador del escenario no está disponible.")
        if draft.revision != expected_revision:
            raise Conflict("El borrador ha cambiado. Recarga antes de publicarlo.")
        if draft.generation is not None and not reviewed_generation:
            raise Conflict("Revisa y confirma el contenido generado antes de publicarlo.")
        number = await self._scenarios.next_version_number(organization_id, scenario_id)
        version = draft.to_version(number, actor, now)
        await self._scenarios.publish(version)
        await self._organizations.audit(
            organization_id, actor, "scenario.version_published", version.id
        )
        return version

    async def set_archived(
        self,
        actor: UUID,
        organization_id: UUID,
        scenario_id: UUID,
        archived: bool,
        now: datetime,
    ) -> Scenario:
        await self._authorize(actor, organization_id, Permission.SCENARIO_MANAGE)
        await self._scenarios.lock_scenario(organization_id, scenario_id)
        scenario = await self._required_scenario(organization_id, scenario_id)
        updated = scenario.archive(now) if archived else scenario.restore()
        await self._scenarios.update_scenario(updated)
        await self._organizations.audit(
            organization_id,
            actor,
            "scenario.archived" if archived else "scenario.restored",
            scenario_id,
        )
        return updated

    async def _authorize(
        self, actor: UUID, organization_id: UUID, permission: Permission
    ) -> OrganizationContext:
        context = await self._access.authorize(actor, organization_id, permission)
        await self._scenarios.set_context(context)
        return context

    async def _required_scenario(self, organization_id: UUID, scenario_id: UUID) -> Scenario:
        scenario = await self._scenarios.get_scenario(organization_id, scenario_id)
        if scenario is None:
            raise ResourceNotFound("El escenario no está disponible.")
        return scenario
