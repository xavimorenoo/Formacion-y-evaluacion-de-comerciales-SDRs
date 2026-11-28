import subprocess
from collections.abc import AsyncIterator
from dataclasses import replace
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import insert
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.organizations.domain.models import OrganizationContext
from app.organizations.domain.roles import Permission
from app.prospects.domain.models import ProspectPersona
from app.prospects.infrastructure.repository import SqlProspectPersonas
from app.scenarios.domain.models import Scenario
from app.scenarios.infrastructure.repository import SqlScenarios
from app.scenarios.infrastructure.tables import scenario_facts
from app.shared.persistence.database import Database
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


async def test_repository_round_trip_rls_and_database_immutability(
    identity: LocalIdentity,
) -> None:
    token_a, profile_a = await identity.account()
    token_b, profile_b = await identity.account()
    org_a = await identity.organization(token_a)
    org_b = await identity.organization(token_b)
    actor_a = UUID(profile_a["id"])
    actor_b = UUID(profile_b["id"])
    tenant_a = UUID(org_a["id"])
    tenant_b = UUID(org_b["id"])
    persona_record = ProspectPersona(uuid4(), tenant_a, persona(), actor_a, NOW)
    scenario = Scenario(
        uuid4(),
        tenant_a,
        "Certificación industrial",
        "Descubrir una necesidad que contradice la web pública.",
        actor_a,
        NOW,
    )
    sealed = version(
        organization_id=tenant_a,
        scenario_id=scenario.id,
        persona_source_id=persona_record.id,
        published_by=actor_a,
    )
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as session, session.begin():
            repository = SqlScenarios(session)
            await repository.set_context(
                OrganizationContext(actor_a, tenant_a, frozenset(Permission))
            )
            personas = SqlProspectPersonas(session)
            await personas.set_context(
                OrganizationContext(actor_a, tenant_a, frozenset(Permission))
            )
            await personas.add(persona_record)
            await repository.add_scenario(scenario)
            await repository.publish(sealed)

        async with database.sessions() as session, session.begin():
            repository = SqlScenarios(session)
            await repository.set_context(
                OrganizationContext(actor_a, tenant_a, frozenset(Permission))
            )
            personas = SqlProspectPersonas(session)
            await personas.set_context(
                OrganizationContext(actor_a, tenant_a, frozenset(Permission))
            )
            assert await personas.list(tenant_a) == [persona_record]
            assert await repository.list_scenarios(tenant_a) == [scenario]
            assert await repository.get_version(tenant_a, sealed.id) == sealed

        async with database.sessions() as session, session.begin():
            repository = SqlScenarios(session)
            await repository.set_context(
                OrganizationContext(actor_b, tenant_b, frozenset({Permission.SCENARIO_READ}))
            )
            assert await repository.get_version(tenant_a, sealed.id) is None
            assert await repository.list_scenarios(tenant_a) == []

        async with database.sessions() as session, session.begin():
            repository = SqlScenarios(session)
            await repository.set_context(
                OrganizationContext(actor_a, tenant_a, frozenset({Permission.ORGANIZATION_READ}))
            )
            assert await repository.get_version(tenant_a, sealed.id) is None

        with pytest.raises(subprocess.CalledProcessError) as immutable:
            local_sql(
                "UPDATE pein.scenario_facts SET description = 'tampered' "
                f"WHERE scenario_version_id = '{sealed.id}'"
            )
        assert "sealed scenario content is immutable" in immutable.value.stderr

        async with database.sessions() as session, session.begin():
            repository = SqlScenarios(session)
            await repository.set_context(
                OrganizationContext(actor_a, tenant_a, frozenset(Permission))
            )
            with pytest.raises(DBAPIError) as runtime_immutable:
                async with session.begin_nested():
                    await session.execute(
                        insert(scenario_facts).values(
                            organization_id=tenant_a,
                            scenario_version_id=sealed.id,
                            id=uuid4(),
                            fact_key="late_fact",
                            name="Fact tardío",
                            description="No puede añadirse después del sellado.",
                            spin_layer="SITUATION",
                            weight=1,
                            category="test",
                            is_noise=False,
                            is_public=False,
                            unlock_condition={"type": "always"},
                            allowed_disclosure="ANSWER_WHEN_ELIGIBLE",
                        )
                    )
            assert getattr(runtime_immutable.value.orig, "sqlstate", None) == "55000"

        foreign = replace(
            sealed,
            id=uuid4(),
            organization_id=tenant_b,
            published_by=actor_b,
            persona_source_id=None,
        )
        async with database.sessions() as session, session.begin():
            repository = SqlScenarios(session)
            await repository.set_context(
                OrganizationContext(actor_b, tenant_b, frozenset(Permission))
            )
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repository.publish(foreign)
    finally:
        await database.close()


async def test_unsealed_version_cannot_be_committed(identity: LocalIdentity) -> None:
    token, profile = await identity.account()
    organization = await identity.organization(token)
    actor = UUID(profile["id"])
    tenant = UUID(organization["id"])
    scenario = Scenario(uuid4(), tenant, "Versión incompleta", "No debe confirmarse.", actor, NOW)
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as session, session.begin():
            repository = SqlScenarios(session)
            await repository.set_context(OrganizationContext(actor, tenant, frozenset(Permission)))
            await repository.add_scenario(scenario)
        with pytest.raises(subprocess.CalledProcessError) as incomplete:
            local_sql(f"""BEGIN;
                INSERT INTO pein.scenario_versions (
                  id, organization_id, scenario_id, version_number, public_brief,
                  persona_snapshot, difficulty, schema_version, content_hash,
                  sealed, published_by, published_at
                ) VALUES (
                  '{uuid4()}', '{tenant}', '{scenario.id}', 1, '{{}}', '{{}}', '{{}}',
                  1, '{"0" * 64}', false, '{actor}', now()
                );
                COMMIT;""")
        assert "scenario version must be sealed before commit" in incomplete.value.stderr
        with pytest.raises(subprocess.CalledProcessError) as empty:
            local_sql(f"""BEGIN;
                INSERT INTO pein.scenario_versions (
                  id, organization_id, scenario_id, version_number, public_brief,
                  persona_snapshot, difficulty, schema_version, content_hash,
                  sealed, published_by, published_at
                ) VALUES (
                  '{uuid4()}', '{tenant}', '{scenario.id}', 1, '{{}}', '{{}}', '{{}}',
                  1, '{"0" * 64}', true, '{actor}', now()
                );
                COMMIT;""")
        assert "sealed scenario version requires a scoring fact" in empty.value.stderr
    finally:
        await database.close()


async def test_scenario_builder_api_saves_validates_publishes_and_archives(
    identity: LocalIdentity,
) -> None:
    token, _ = await identity.account()
    organization = await identity.organization(token)
    tenant = organization["id"]
    headers = identity.headers(token)
    created = await identity.api.post(
        f"/v1/organizations/{tenant}/scenarios",
        headers=headers,
        json={
            "title": "Descubrimiento industrial",
            "description": "Validar una necesidad operativa antes de presentar la solución.",
        },
    )
    assert created.status_code == 201, created.text
    detail = created.json()
    scenario_id = detail["id"]
    assert detail["status"] == "DRAFT"
    assert detail["draft"]["validation_issues"] == []

    catalog = await identity.api.get(f"/v1/organizations/{tenant}/scenarios", headers=headers)
    assert catalog.status_code == 200, catalog.text
    assert catalog.json()["scenarios"][0]["status"] == "DRAFT"
    assert "scenario.publish" in catalog.json()["permissions"]

    payload = _draft_update(detail["draft"])
    payload["dependencies"] = [
        {
            "fact_key": "need_to_discover",
            "prerequisite_fact_key": "missing_fact",
            "required_provenance": "DISCOVERED",
        }
    ]
    saved = await identity.api.put(
        f"/v1/organizations/{tenant}/scenarios/{scenario_id}/draft",
        headers=headers,
        json=payload,
    )
    assert saved.status_code == 200, saved.text
    invalid = saved.json()
    assert "fact inexistente" in invalid["draft"]["validation_issues"][0]

    rejected = await identity.api.post(
        f"/v1/organizations/{tenant}/scenarios/{scenario_id}/publish",
        headers=headers,
        json={"revision": invalid["draft"]["revision"]},
    )
    assert rejected.status_code == 422, rejected.text

    repaired_payload = _draft_update(invalid["draft"])
    repaired_payload["dependencies"] = []
    repaired = await identity.api.put(
        f"/v1/organizations/{tenant}/scenarios/{scenario_id}/draft",
        headers=headers,
        json=repaired_payload,
    )
    assert repaired.status_code == 200, repaired.text
    ready = repaired.json()
    assert ready["draft"]["validation_issues"] == []

    stale = await identity.api.put(
        f"/v1/organizations/{tenant}/scenarios/{scenario_id}/draft",
        headers=headers,
        json=repaired_payload,
    )
    assert stale.status_code == 409

    published = await identity.api.post(
        f"/v1/organizations/{tenant}/scenarios/{scenario_id}/publish",
        headers=headers,
        json={"revision": ready["draft"]["revision"]},
    )
    assert published.status_code == 201, published.text
    assert published.json()["number"] == 1
    assert len(published.json()["content_hash"]) == 64

    refreshed = await identity.api.get(
        f"/v1/organizations/{tenant}/scenarios/{scenario_id}", headers=headers
    )
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["status"] == "PUBLISHED"
    assert refreshed.json()["versions"][0]["number"] == 1

    archived = await identity.api.patch(
        f"/v1/organizations/{tenant}/scenarios/{scenario_id}/state",
        headers=headers,
        json={"archived": True},
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "ARCHIVED"


def _draft_update(draft: dict[str, object]) -> dict[str, object]:
    fields = (
        "revision",
        "title",
        "description",
        "public_brief",
        "persona",
        "persona_source_id",
        "difficulty",
        "facts",
        "dependencies",
        "objections",
    )
    return {field: draft[field] for field in fields}


@pytest.mark.parametrize(
    "role,can_read,can_manage",
    [
        ("SalesManager", True, True),
        ("Coach", True, False),
        ("SDR", True, False),
        ("Candidate", False, False),
    ],
)
async def test_scenario_builder_api_enforces_role_capabilities(
    identity: LocalIdentity,
    role: str,
    can_read: bool,
    can_manage: bool,
) -> None:
    admin, _ = await identity.account()
    staff, profile = await identity.account()
    organization = await identity.organization(admin)
    tenant = organization["id"]
    member = await identity.api.post(
        f"/v1/organizations/{tenant}/members",
        headers=identity.headers(admin),
        json={"user_id": profile["id"], "roles": [role]},
    )
    assert member.status_code == 201, member.text
    headers = identity.headers(staff)
    catalog = await identity.api.get(f"/v1/organizations/{tenant}/scenarios", headers=headers)
    assert catalog.status_code == (200 if can_read else 403)
    created = await identity.api.post(
        f"/v1/organizations/{tenant}/scenarios",
        headers=headers,
        json={"title": "Permisos", "description": "Escenario de control de acceso."},
    )
    assert created.status_code == (201 if can_manage else 403)
