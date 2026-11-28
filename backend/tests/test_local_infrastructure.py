import os

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.shared.persistence.database import Database

pytestmark = pytest.mark.integration


async def test_real_dependencies_are_reported_by_the_api() -> None:
    app = create_app(Settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/ready")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ready",
            "checks": [
                {"name": "application", "ready": True},
                {"name": "postgresql", "ready": True},
                {"name": "redis", "ready": True},
            ],
        }


async def test_runtime_role_is_limited_and_each_session_is_independent() -> None:
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as first, database.sessions() as second:
            assert first is not second
            result = await first.execute(
                text(
                    "SELECT current_user, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
            assert result.one() == ("pein_runtime", False, False, False, False)
            rights = await first.execute(
                text(
                    "SELECT has_schema_privilege(current_user, 'pein', 'USAGE'), "
                    "has_schema_privilege(current_user, 'pein', 'CREATE'), "
                    "has_schema_privilege(current_user, 'auth', 'USAGE')"
                )
            )
            assert rights.one() == (True, False, True)
            with pytest.raises(ProgrammingError) as denied:
                async with first.begin_nested():
                    await first.execute(text("SELECT 1 FROM auth.users LIMIT 0"))
            assert getattr(denied.value.orig, "sqlstate", None) == "42501"
            assert (await second.execute(text("SELECT 1"))).scalar_one() == 1
    finally:
        await database.close()


async def test_initial_migration_is_present_and_private_schema_is_not_exposed() -> None:
    settings = Settings()
    assert settings.migration_database_url is not None
    database = Database(settings.migration_database_url.get_secret_value())
    try:
        async with database.engine.connect() as connection:
            revision = await connection.execute(
                text("SELECT version_num FROM pein_meta.alembic_version")
            )
            assert revision.scalar_one() == "c7e8b4d2a190"
            grants = await connection.execute(
                text(
                    "SELECT has_schema_privilege('anon', 'pein', 'USAGE'), "
                    "has_schema_privilege('authenticated', 'pein', 'USAGE'), "
                    "has_schema_privilege('service_role', 'pein', 'USAGE')"
                )
            )
            assert grants.one() == (False, False, False)
            scenario_grants = await connection.execute(
                text(
                    "SELECT has_table_privilege('anon', 'pein.scenarios', 'SELECT'), "
                    "has_table_privilege('authenticated', 'pein.scenarios', 'SELECT'), "
                    "has_table_privilege('service_role', 'pein.scenarios', 'SELECT'), "
                    "has_table_privilege('pein_runtime', 'pein.scenarios', 'SELECT')"
                )
            )
            assert scenario_grants.one() == (False, False, False, True)
            scenario_rls = await connection.execute(
                text(
                    "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'pein' AND c.relname IN "
                    "('prospect_personas', 'scenarios', 'scenario_drafts', "
                    "'scenario_versions', 'scenario_facts', "
                    "'scenario_fact_dependencies', 'scenario_objections') "
                    "AND c.relrowsecurity AND c.relforcerowsecurity"
                )
            )
            assert scenario_rls.scalar_one() == 7
            simulation_grants = await connection.execute(
                text(
                    "SELECT has_table_privilege('anon', 'pein.simulations', 'SELECT'), "
                    "has_table_privilege('authenticated', 'pein.simulations', 'SELECT'), "
                    "has_table_privilege('service_role', 'pein.simulations', 'SELECT'), "
                    "has_table_privilege('pein_runtime', 'pein.simulations', 'SELECT')"
                )
            )
            assert simulation_grants.one() == (False, False, False, True)
            simulation_rls = await connection.execute(
                text(
                    "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'pein' AND c.relname IN "
                    "('simulations', 'simulation_branches', 'simulation_commands', "
                    "'simulation_turns', 'simulation_events', "
                    "'simulation_state_snapshots', 'discovered_facts', 'simulation_turn_leases') "
                    "AND c.relrowsecurity AND c.relforcerowsecurity"
                )
            )
            assert simulation_rls.scalar_one() == 8
            lease_grants = await connection.execute(
                text(
                    "SELECT has_table_privilege('anon', 'pein.simulation_turn_leases', 'SELECT'), "
                    "has_table_privilege('authenticated', "
                    "'pein.simulation_turn_leases', 'SELECT'), "
                    "has_table_privilege('pein_runtime', 'pein.simulation_turn_leases', 'DELETE')"
                )
            )
            assert lease_grants.one() == (False, False, True)
            tables = await connection.execute(
                text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'pein'")
            )
            assert tables.scalar_one() == 34
    finally:
        await database.close()


async def test_supabase_auth_storage_and_studio_respond() -> None:
    async with httpx.AsyncClient(timeout=10) as client:
        base = os.environ.get("PEIN_TEST_SUPABASE_URL", "http://127.0.0.1:15421")
        assert (await client.get(base + "/auth/v1/health")).status_code == 200
        assert (await client.get(base + "/storage/v1/status")).status_code == 200
        assert (
            await client.get("http://127.0.0.1:15423", follow_redirects=True)
        ).status_code == 200
