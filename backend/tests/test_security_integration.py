"""Real Redis, database, Auth and private Storage security checks (local only)."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from starlette.websockets import WebSocketDisconnect

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.shared.persistence.database import Database
from app.shared.security.rate_limits import RedisRateCounter
from tests.asgi_socket import websocket
from tests.local_identity import LocalIdentity
from tests.test_scenario_integration import identity as identity
from tests.test_voice_integration import practice

pytestmark = pytest.mark.integration
ORIGIN = "http://127.0.0.1:5173"


async def test_trigger_guards_pin_trusted_search_paths_and_remain_invokers() -> None:
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as session:
            guards = (
                await session.execute(
                    text("""
                    SELECT p.proname, p.prosecdef, p.proconfig
                    FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                    WHERE n.nspname='pein' AND p.prorettype='trigger'::regtype
                    AND p.proname IN (
                        'guard_evaluation_job', 'guard_candidate_claim_role',
                        'guard_candidate_assessment', 'guard_candidate_slot',
                        'require_candidate_battery'
                    )
                    ORDER BY p.proname
                    """)
                )
            ).all()
            assert {name for name, _, _ in guards} == {
                "guard_evaluation_job",
                "guard_candidate_claim_role",
                "guard_candidate_assessment",
                "guard_candidate_slot",
                "require_candidate_battery",
            }
            assert all(not definer for _, definer, _ in guards)
            assert all(
                "search_path=pg_catalog, pg_temp" in (config or []) for _, _, config in guards
            )
    finally:
        await database.close()


async def test_two_redis_clients_share_atomic_limits_and_expiring_keys() -> None:
    settings = Settings()
    assert settings.redis_url is not None
    key = "pein:security-test:" + uuid4().hex
    async with (
        Redis.from_url(settings.redis_url.get_secret_value()) as first,
        Redis.from_url(settings.redis_url.get_secret_value()) as second,
    ):
        try:
            counters = (RedisRateCounter(first), RedisRateCounter(second))
            results = await asyncio.gather(
                *(counters[index % 2].hit(key, 5, 1) for index in range(20))
            )
            assert results.count(0) == 5
            assert all(value in {0, 1} for value in results)
            ttl = await first.pttl(key)
            assert 0 < ttl <= 1000
            assert await counters[1].hit(key, 5, 1) == 1
            assert await second.pttl(key) <= ttl
            await asyncio.sleep(1.05)
            assert await counters[1].hit(key, 5, 1) == 0
        finally:
            await first.delete(key)


async def test_all_private_tables_force_rls_and_api_roles_have_no_schema_access() -> None:
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as session:
            tables = (
                await session.execute(
                    text("""
                SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='pein' AND c.relkind='r' ORDER BY c.relname
            """)
                )
            ).all()
            assert len(tables) == 34
            catalogs = {"roles", "permissions", "role_permissions"}
            private = [row for row in tables if row[0] not in catalogs]
            assert len(private) == 31
            assert all(enabled and forced for _, enabled, forced in private)
            for name in catalogs:
                rights = (
                    await session.execute(
                        text("""
                    SELECT has_table_privilege(current_user, :table, 'SELECT'),
                      has_table_privilege(current_user, :table, 'INSERT'),
                      has_table_privilege(current_user, :table, 'UPDATE'),
                      has_table_privilege(current_user, :table, 'DELETE')
                """),
                        {"table": "pein." + name},
                    )
                ).one()
                assert rights == (True, False, False, False)
            grants = (
                await session.execute(
                    text("""
                SELECT has_schema_privilege('anon','pein','USAGE'),
                  has_schema_privilege('authenticated','pein','USAGE'),
                  has_schema_privilege('service_role','pein','USAGE')
            """)
                )
            ).one()
            assert grants == (False, False, False)
    finally:
        await database.close()


async def test_expired_live_token_closes_before_another_message_is_processed(
    identity: LocalIdentity, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, organization, started = await practice(identity)
    app = create_app(Settings())
    base = f"/v1/organizations/{organization}/simulations/{started['id']}"
    async with app.router.lifespan_context(app), websocket(app, base + "/live", ORIGIN) as socket:
        await socket.send_json({"type": "authenticate", "access_token": token})
        assert (await socket.receive_json())["type"] == "ready"
        for frame in ({"text": "{"}, {"bytes": b"not JSON"}, {"text": "[" * 6000}):
            await socket.incoming.put({"type": "websocket.receive", **frame})
            assert (await socket.receive_json())["type"] == "error"
            await socket.send_json({"type": "ping"})
            assert (await socket.receive_json())["type"] == "pong"
        with monkeypatch.context() as clock:
            clock.setattr(
                "app.simulations.api.routes.utc_now", lambda: datetime.now(UTC) + timedelta(hours=2)
            )
            await socket.send_json({"type": "ping"})
            with pytest.raises(WebSocketDisconnect) as closed:
                await socket.receive_json()
            assert closed.value.code == 4401
    current = await identity.api.get(base, headers=identity.headers(token))
    assert current.status_code == 200
    assert current.json()["revision"] == 1 and current.json()["turns"] == []


async def test_private_storage_and_data_api_remain_closed_to_application_tokens(
    identity: LocalIdentity,
) -> None:
    token, _ = await identity.account()
    settings = Settings()
    assert settings.supabase_url == "http://127.0.0.1:15421"
    assert settings.supabase_publishable_key is not None
    bucket = "security-test-" + uuid4().hex
    path = settings.supabase_url + "/storage/v1"
    response = await identity.auth.post(
        path + "/bucket", json={"id": bucket, "name": bucket, "public": False}
    )
    assert response.status_code == 200
    try:
        created = await identity.auth.post(
            path + "/object/" + bucket + "/probe.txt",
            content=b"security probe",
            headers={"Content-Type": "text/plain"},
        )
        assert created.status_code == 200
        async with httpx.AsyncClient() as client:
            for bearer in (None, token):
                headers = {"apikey": settings.supabase_publishable_key}
                if bearer:
                    headers["Authorization"] = "Bearer " + bearer
                for suffix in (
                    "/object/" + bucket + "/probe.txt",
                    "/object/public/" + bucket + "/probe.txt",
                ):
                    assert (await client.get(path + suffix, headers=headers)).status_code >= 400
                upload = await client.post(
                    path + "/object/" + bucket + "/untrusted.txt",
                    headers={**headers, "Content-Type": "text/plain"},
                    content=b"not permitted",
                )
                assert upload.status_code >= 400
                signed = await client.post(
                    path + "/object/sign/" + bucket + "/probe.txt",
                    headers=headers,
                    json={"expiresIn": 60},
                )
                assert signed.status_code >= 400
                direct = await client.get(
                    settings.supabase_url + "/rest/v1/users?select=*",
                    headers={**headers, "Accept-Profile": "pein"},
                )
                assert direct.status_code in {403, 406}
    finally:
        deleted = await identity.auth.request(
            "DELETE", path + "/object/" + bucket, json={"prefixes": ["probe.txt", "untrusted.txt"]}
        )
        assert deleted.status_code == 200
        assert (await identity.auth.delete(path + "/bucket/" + bucket)).status_code == 200


async def test_authenticated_validation_does_not_echo_sensitive_input(
    identity: LocalIdentity,
) -> None:
    token, _ = await identity.account()
    response = await identity.api.post(
        "/v1/organizations",
        headers=identity.headers(token),
        json={"name": "credential-sentinel" * 30, "slug": "test"},
    )
    assert response.status_code == 422
    assert "credential-sentinel" not in response.text
