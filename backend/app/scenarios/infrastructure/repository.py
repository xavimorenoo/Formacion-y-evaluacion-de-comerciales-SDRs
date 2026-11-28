"""Tenant-scoped PostgreSQL repository for scenario catalogs and sealed versions."""

from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.scenarios.domain.conditions import condition_from_data, condition_to_data
from app.scenarios.domain.models import (
    AllowedDisclosure,
    FactDependency,
    RequiredProvenance,
    Scenario,
    ScenarioDraft,
    ScenarioFact,
    ScenarioObjection,
    ScenarioOverview,
    ScenarioVersion,
    ScenarioVersionSummary,
    SpinLayer,
)
from app.scenarios.infrastructure.serialization import (
    dependencies_from_data,
    dependencies_to_data,
    difficulty_from_data,
    difficulty_to_data,
    facts_from_data,
    facts_to_data,
    generation_from_data,
    generation_to_data,
    objections_from_data,
    objections_to_data,
    persona_from_data,
    persona_to_data,
    public_brief_from_data,
    public_brief_to_data,
)
from app.scenarios.infrastructure.tables import (
    scenario_drafts,
    scenario_fact_dependencies,
    scenario_facts,
    scenario_objections,
    scenario_versions,
    scenarios,
)
from app.shared.errors import Conflict
from app.shared.persistence.context import set_context


class SqlScenarios:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def set_context(self, context: OrganizationContext) -> None:
        await set_context(
            self._session,
            user_id=str(context.user_id),
            organization_id=str(context.organization_id),
            can_read_scenarios=str(Permission.SCENARIO_READ in context.permissions).lower(),
            can_manage_scenarios=str(Permission.SCENARIO_MANAGE in context.permissions).lower(),
            can_publish_scenarios=str(Permission.SCENARIO_PUBLISH in context.permissions).lower(),
        )

    async def add_scenario(self, scenario: Scenario) -> None:
        await self._session.execute(
            insert(scenarios).values(
                id=scenario.id,
                organization_id=scenario.organization_id,
                title=scenario.title,
                description=scenario.description,
                created_by=scenario.created_by,
                created_at=scenario.created_at,
                archived_at=scenario.archived_at,
            )
        )

    async def list_scenarios(self, organization_id: UUID) -> list[Scenario]:
        rows = (
            (
                await self._session.execute(
                    select(scenarios)
                    .where(scenarios.c.organization_id == organization_id)
                    .order_by(scenarios.c.title, scenarios.c.id)
                )
            )
            .mappings()
            .all()
        )
        return [_scenario_from_row(row) for row in rows]

    async def get_scenario(self, organization_id: UUID, scenario_id: UUID) -> Scenario | None:
        row = (
            (
                await self._session.execute(
                    select(scenarios).where(
                        scenarios.c.organization_id == organization_id,
                        scenarios.c.id == scenario_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return _scenario_from_row(row) if row is not None else None

    async def list_overviews(self, organization_id: UUID) -> list[ScenarioOverview]:
        latest = (
            select(
                scenario_versions.c.organization_id,
                scenario_versions.c.scenario_id,
                func.max(scenario_versions.c.version_number).label("latest_version_number"),
                func.max(scenario_versions.c.published_at).label("latest_published_at"),
            )
            .where(scenario_versions.c.sealed)
            .group_by(
                scenario_versions.c.organization_id,
                scenario_versions.c.scenario_id,
            )
            .subquery()
        )
        rows = (
            (
                await self._session.execute(
                    select(
                        *scenarios.c,
                        latest.c.latest_version_number,
                        latest.c.latest_published_at,
                    )
                    .outerjoin(
                        latest,
                        (latest.c.organization_id == scenarios.c.organization_id)
                        & (latest.c.scenario_id == scenarios.c.id),
                    )
                    .where(scenarios.c.organization_id == organization_id)
                    .order_by(scenarios.c.archived_at.nulls_first(), scenarios.c.title)
                )
            )
            .mappings()
            .all()
        )
        return [
            ScenarioOverview(
                scenario=_scenario_from_row(row),
                latest_version_number=cast(int | None, row["latest_version_number"]),
                latest_published_at=cast(datetime | None, row["latest_published_at"]),
            )
            for row in rows
        ]

    async def update_scenario(self, scenario: Scenario) -> None:
        await self._session.execute(
            update(scenarios)
            .where(
                scenarios.c.organization_id == scenario.organization_id,
                scenarios.c.id == scenario.id,
            )
            .values(
                title=scenario.title,
                description=scenario.description,
                archived_at=scenario.archived_at,
            )
        )

    async def lock_scenario(self, organization_id: UUID, scenario_id: UUID) -> None:
        await self._session.execute(
            select(scenarios.c.id)
            .where(
                scenarios.c.organization_id == organization_id,
                scenarios.c.id == scenario_id,
            )
            .with_for_update()
        )

    async def add_draft(self, draft: ScenarioDraft) -> None:
        await self._session.execute(insert(scenario_drafts).values(**_draft_values(draft)))

    async def get_draft(self, organization_id: UUID, scenario_id: UUID) -> ScenarioDraft | None:
        row = (
            (
                await self._session.execute(
                    select(scenario_drafts, scenarios.c.title, scenarios.c.description)
                    .join(
                        scenarios,
                        (scenarios.c.organization_id == scenario_drafts.c.organization_id)
                        & (scenarios.c.id == scenario_drafts.c.scenario_id),
                    )
                    .where(
                        scenario_drafts.c.organization_id == organization_id,
                        scenario_drafts.c.scenario_id == scenario_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return _draft_from_row(row) if row is not None else None

    async def save_draft(self, draft: ScenarioDraft, expected_revision: int) -> None:
        values = _draft_values(draft)
        del values["organization_id"]
        del values["scenario_id"]
        del values["generation"]
        result = await self._session.execute(
            update(scenario_drafts)
            .where(
                scenario_drafts.c.organization_id == draft.organization_id,
                scenario_drafts.c.scenario_id == draft.scenario_id,
                scenario_drafts.c.revision == expected_revision,
            )
            .values(**values)
            .returning(scenario_drafts.c.revision)
        )
        if result.scalar_one_or_none() is None:
            raise Conflict(
                "El borrador ha cambiado en otra sesión. Recarga antes de volver a guardar."
            )
        await self._session.execute(
            update(scenarios)
            .where(
                scenarios.c.organization_id == draft.organization_id,
                scenarios.c.id == draft.scenario_id,
            )
            .values(title=draft.title, description=draft.description)
        )

    async def next_version_number(self, organization_id: UUID, scenario_id: UUID) -> int:
        result = await self._session.execute(
            select(func.coalesce(func.max(scenario_versions.c.version_number), 0) + 1).where(
                scenario_versions.c.organization_id == organization_id,
                scenario_versions.c.scenario_id == scenario_id,
            )
        )
        return cast(int, result.scalar_one())

    async def list_versions(
        self, organization_id: UUID, scenario_id: UUID
    ) -> list[ScenarioVersionSummary]:
        rows = (
            (
                await self._session.execute(
                    select(
                        scenario_versions.c.id,
                        scenario_versions.c.version_number,
                        scenario_versions.c.content_hash,
                        scenario_versions.c.published_by,
                        scenario_versions.c.published_at,
                    )
                    .where(
                        scenario_versions.c.organization_id == organization_id,
                        scenario_versions.c.scenario_id == scenario_id,
                        scenario_versions.c.sealed,
                    )
                    .order_by(scenario_versions.c.version_number.desc())
                )
            )
            .mappings()
            .all()
        )
        return [
            ScenarioVersionSummary(
                id=cast(UUID, row["id"]),
                number=cast(int, row["version_number"]),
                content_hash=cast(str, row["content_hash"]),
                published_by=cast(UUID, row["published_by"]),
                published_at=cast(datetime, row["published_at"]),
            )
            for row in rows
        ]

    async def publish(self, version: ScenarioVersion) -> None:
        await self._session.execute(
            insert(scenario_versions).values(
                id=version.id,
                organization_id=version.organization_id,
                scenario_id=version.scenario_id,
                version_number=version.number,
                public_brief=public_brief_to_data(version.public_brief),
                persona_source_id=version.persona_source_id,
                persona_snapshot=persona_to_data(version.persona),
                difficulty=difficulty_to_data(version.difficulty),
                schema_version=version.schema_version,
                content_hash=version.content_hash,
                sealed=False,
                published_by=version.published_by,
                published_at=version.published_at,
            )
        )
        fact_ids = {fact.key: fact.id for fact in version.facts}
        await self._session.execute(
            insert(scenario_facts),
            [
                {
                    "organization_id": version.organization_id,
                    "scenario_version_id": version.id,
                    "id": fact.id,
                    "fact_key": fact.key,
                    "name": fact.name,
                    "description": fact.description,
                    "spin_layer": fact.spin_layer.value,
                    "weight": fact.weight,
                    "category": fact.category,
                    "is_noise": fact.is_noise,
                    "is_public": fact.is_public,
                    "unlock_condition": condition_to_data(fact.unlock_condition),
                    "allowed_disclosure": fact.allowed_disclosure.value,
                    "contradicts_fact_id": fact_ids[fact.contradicts_public_fact_key]
                    if fact.contradicts_public_fact_key is not None
                    else None,
                }
                for fact in version.facts
            ],
        )
        if version.dependencies:
            await self._session.execute(
                insert(scenario_fact_dependencies),
                [
                    {
                        "organization_id": version.organization_id,
                        "scenario_version_id": version.id,
                        "fact_id": fact_ids[item.fact_key],
                        "prerequisite_fact_id": fact_ids[item.prerequisite_fact_key],
                        "required_provenance": item.required_provenance.value,
                    }
                    for item in version.dependencies
                ],
            )
        if version.objections:
            await self._session.execute(
                insert(scenario_objections),
                [
                    {
                        "organization_id": version.organization_id,
                        "scenario_version_id": version.id,
                        "id": item.id,
                        "code": item.code,
                        "statement": item.statement,
                        "trigger_condition": condition_to_data(item.trigger_condition),
                        "resolution_condition": condition_to_data(item.resolution_condition),
                        "allowed_responses": list(item.allowed_responses),
                        "priority": item.priority,
                    }
                    for item in version.objections
                ],
            )
        await self._session.execute(
            update(scenario_versions)
            .where(
                scenario_versions.c.organization_id == version.organization_id,
                scenario_versions.c.id == version.id,
                ~scenario_versions.c.sealed,
            )
            .values(sealed=True)
        )

    async def get_version(self, organization_id: UUID, version_id: UUID) -> ScenarioVersion | None:
        row = (
            (
                await self._session.execute(
                    select(scenario_versions).where(
                        scenario_versions.c.organization_id == organization_id,
                        scenario_versions.c.id == version_id,
                        scenario_versions.c.sealed,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        fact_rows = (
            (
                await self._session.execute(
                    select(scenario_facts)
                    .where(
                        scenario_facts.c.organization_id == organization_id,
                        scenario_facts.c.scenario_version_id == version_id,
                    )
                    .order_by(scenario_facts.c.fact_key)
                )
            )
            .mappings()
            .all()
        )
        keys_by_id = {
            cast(UUID, fact_row["id"]): cast(str, fact_row["fact_key"]) for fact_row in fact_rows
        }
        facts = tuple(
            ScenarioFact(
                id=cast(UUID, fact_row["id"]),
                key=cast(str, fact_row["fact_key"]),
                name=cast(str, fact_row["name"]),
                description=cast(str, fact_row["description"]),
                spin_layer=SpinLayer(cast(str, fact_row["spin_layer"])),
                weight=cast(int, fact_row["weight"]),
                category=cast(str, fact_row["category"]),
                is_noise=cast(bool, fact_row["is_noise"]),
                is_public=cast(bool, fact_row["is_public"]),
                unlock_condition=condition_from_data(fact_row["unlock_condition"]),
                allowed_disclosure=AllowedDisclosure(cast(str, fact_row["allowed_disclosure"])),
                contradicts_public_fact_key=keys_by_id.get(
                    cast(UUID, fact_row["contradicts_fact_id"])
                )
                if fact_row["contradicts_fact_id"] is not None
                else None,
            )
            for fact_row in fact_rows
        )
        dependency_rows = (
            (
                await self._session.execute(
                    select(scenario_fact_dependencies).where(
                        scenario_fact_dependencies.c.organization_id == organization_id,
                        scenario_fact_dependencies.c.scenario_version_id == version_id,
                    )
                )
            )
            .mappings()
            .all()
        )
        dependencies = tuple(
            FactDependency(
                fact_key=keys_by_id[cast(UUID, item["fact_id"])],
                prerequisite_fact_key=keys_by_id[cast(UUID, item["prerequisite_fact_id"])],
                required_provenance=RequiredProvenance(cast(str, item["required_provenance"])),
            )
            for item in dependency_rows
        )
        objection_rows = (
            (
                await self._session.execute(
                    select(scenario_objections)
                    .where(
                        scenario_objections.c.organization_id == organization_id,
                        scenario_objections.c.scenario_version_id == version_id,
                    )
                    .order_by(scenario_objections.c.code)
                )
            )
            .mappings()
            .all()
        )
        objections = tuple(
            ScenarioObjection(
                id=cast(UUID, item["id"]),
                code=cast(str, item["code"]),
                statement=cast(str, item["statement"]),
                trigger_condition=condition_from_data(item["trigger_condition"]),
                resolution_condition=condition_from_data(item["resolution_condition"]),
                allowed_responses=tuple(cast(list[str], item["allowed_responses"])),
                priority=cast(int, item["priority"]),
            )
            for item in objection_rows
        )
        version = ScenarioVersion(
            id=cast(UUID, row["id"]),
            organization_id=cast(UUID, row["organization_id"]),
            scenario_id=cast(UUID, row["scenario_id"]),
            number=cast(int, row["version_number"]),
            public_brief=public_brief_from_data(row["public_brief"]),
            persona=persona_from_data(row["persona_snapshot"]),
            persona_source_id=cast(UUID | None, row["persona_source_id"]),
            difficulty=difficulty_from_data(row["difficulty"]),
            facts=facts,
            dependencies=dependencies,
            objections=objections,
            published_by=cast(UUID, row["published_by"]),
            published_at=cast(datetime, row["published_at"]),
            schema_version=cast(int, row["schema_version"]),
        )
        if version.content_hash != row["content_hash"]:
            raise Conflict("La versión sellada no coincide con su huella canónica.")
        return version


def _scenario_from_row(row: object) -> Scenario:
    values = cast(dict[str, object], row)
    return Scenario(
        id=cast(UUID, values["id"]),
        organization_id=cast(UUID, values["organization_id"]),
        title=cast(str, values["title"]),
        description=cast(str, values["description"]),
        created_by=cast(UUID, values["created_by"]),
        created_at=cast(datetime, values["created_at"]),
        archived_at=cast(datetime | None, values["archived_at"]),
    )


def _draft_values(draft: ScenarioDraft) -> dict[str, object]:
    return {
        "organization_id": draft.organization_id,
        "scenario_id": draft.scenario_id,
        "public_brief": public_brief_to_data(draft.public_brief),
        "persona_source_id": draft.persona_source_id,
        "persona_snapshot": persona_to_data(draft.persona),
        "difficulty": difficulty_to_data(draft.difficulty),
        "facts": facts_to_data(draft.facts),
        "dependencies": dependencies_to_data(draft.dependencies),
        "objections": objections_to_data(draft.objections),
        "generation": generation_to_data(draft.generation),
        "revision": draft.revision,
        "updated_by": draft.updated_by,
        "updated_at": draft.updated_at,
    }


def _draft_from_row(row: object) -> ScenarioDraft:
    values = cast(dict[str, object], row)
    return ScenarioDraft(
        scenario_id=cast(UUID, values["scenario_id"]),
        organization_id=cast(UUID, values["organization_id"]),
        title=cast(str, values["title"]),
        description=cast(str, values["description"]),
        public_brief=public_brief_from_data(values["public_brief"]),
        persona=persona_from_data(values["persona_snapshot"]),
        persona_source_id=cast(UUID | None, values["persona_source_id"]),
        difficulty=difficulty_from_data(values["difficulty"]),
        facts=facts_from_data(values["facts"]),
        dependencies=dependencies_from_data(values["dependencies"]),
        objections=objections_from_data(values["objections"]),
        revision=cast(int, values["revision"]),
        updated_by=cast(UUID, values["updated_by"]),
        updated_at=cast(datetime, values["updated_at"]),
        generation=generation_from_data(values["generation"]),
    )
