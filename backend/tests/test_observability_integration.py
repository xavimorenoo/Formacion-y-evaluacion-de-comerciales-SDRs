import asyncio
import json
import os
import statistics
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter
from typing import cast
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.bootstrap.telemetry_maintenance import prune
from app.observability.infrastructure.tables import ai_runs
from app.observability.infrastructure.writer import AIRunRecorder
from app.shared.persistence.context import set_context
from app.shared.persistence.database import Database
from app.shared.telemetry.ai import AIEvent
from app.shared.telemetry.context import activity_scope
from app.shared.telemetry.metrics import Metrics
from tests.asgi_socket import websocket
from tests.local_identity import LocalIdentity, local_sql
from tests.test_voice_integration import practice

pytestmark = pytest.mark.integration
ORIGIN = "http://127.0.0.1:5173"


@dataclass
class Monitored:
    identity: LocalIdentity
    app: FastAPI
    recorder: AIRunRecorder
    metrics: Metrics


@pytest.fixture
async def monitored() -> AsyncIterator[Monitored]:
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
        case = Monitored(fixture, app, app.state.telemetry, app.state.metrics)
        try:
            yield case
        finally:
            await case.recorder.flush()
            await fixture.cleanup()


async def turn(case: Monitored, token: str, organization: str, simulation: str) -> None:
    async with websocket(
        case.app, f"/v1/organizations/{organization}/simulations/{simulation}/live", ORIGIN
    ) as socket:
        await socket.send_json({"type": "authenticate", "access_token": token})
        assert (await socket.receive_json())["type"] == "ready"
        await socket.send_json(
            {
                "type": "turn",
                "command_id": str(uuid4()),
                "expected_revision": 1,
                "text": "¿Cómo gestionáis actualmente este proceso?",
            }
        )
        assert (await socket.receive_json())["session"]["revision"] == 2


async def test_real_ai_history_is_admin_only_scoped_and_revocable(monitored: Monitored) -> None:
    identity = monitored.identity
    token, organization, started = await practice(identity)
    await turn(monitored, token, organization, started["id"])
    await monitored.recorder.flush()
    base = f"/v1/organizations/{organization}"
    url = base + "/observability/ai-runs"
    headers = identity.headers(token)
    history = await identity.api.get(url, headers=headers)
    assert history.status_code == 200, history.text
    assert history.headers["cache-control"] == "no-store"
    items = history.json()["items"]
    assert items and "prospect_reply" in {item["operation"] for item in items}
    assert all(
        item["organization_id"] == organization and item["simulation_id"] == started["id"]
        for item in items
    )
    assert all(
        item["correlation_id"] and item["prompt_hash"] and item["status"] == "success"
        for item in items
    )
    assert all(item["input_tokens"] is None and item["cost"] is None for item in items)
    assert "¿Cómo gestionáis" not in history.text and '"messages"' not in history.text
    assert (await identity.api.get(url)).status_code == 401
    for role in ("SalesManager", "Coach", "SDR", "Candidate"):
        other, profile = await identity.account()
        assert (
            await identity.api.post(
                base + "/members", headers=headers, json={"user_id": profile["id"], "roles": [role]}
            )
        ).status_code == 201
        assert (await identity.api.get(url, headers=identity.headers(other))).status_code == 403
    stranger, _ = await identity.account()
    assert (await identity.api.get(url, headers=identity.headers(stranger))).status_code in {
        403,
        404,
    }
    assert (await identity.api.get(url, headers=headers, params={"limit": 101})).status_code == 422
    assert (
        await identity.api.get(url, headers=headers, params={"start": "2020-01-01T00:00:00Z"})
    ).status_code == 422
    local_sql(
        "UPDATE pein.organization_memberships SET active=false "
        f"WHERE organization_id='{organization}' "
        f"AND user_id IN (SELECT id FROM pein.users WHERE auth_subject='{identity.subjects[0]}');"
    )
    assert (await identity.api.get(url, headers=headers)).status_code in {403, 404}


async def test_usage_keeps_unknowns_currencies_and_duplicate_event_id_separate(
    monitored: Monitored,
) -> None:
    identity = monitored.identity
    token, _ = await identity.account()
    org = UUID((await identity.organization(token))["id"])
    first = AIEvent(
        "scenario_generation",
        "fake",
        "qa-model",
        "success",
        12,
        prompt_name="qa_prompt",
        prompt_version=1,
        prompt_hash="a" * 64,
        organization_id=org,
    )
    for event in (
        first,
        first,
        replace(first, id=uuid4(), currency="USD", input_tokens=12, output_tokens=8, cost=0.5),
        replace(first, id=uuid4(), currency="EUR", input_tokens=9, cost=0.2),
    ):
        monitored.recorder.record(event)
    await monitored.recorder.flush()
    base = f"/v1/organizations/{org}/observability"
    history = await identity.api.get(base + "/ai-runs", headers=identity.headers(token))
    assert history.status_code == 200 and history.json()["total"] == 3, history.text
    usage = await identity.api.get(base + "/ai-usage", headers=identity.headers(token))
    assert usage.status_code == 200, usage.text
    groups = {item["currency"]: item for item in usage.json()["groups"]}
    assert groups[None]["input_tokens"] is None and groups[None]["cost"] is None
    assert groups["USD"]["input_tokens"] == 12 and groups["USD"]["cost"] == 0.5
    assert groups["EUR"]["output_tokens"] is None and groups["EUR"]["known_output_runs"] == 0
    assert not usage.json()["truncated"]
    settings = Settings()
    assert settings.database_url is not None and settings.worker_database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as session, session.begin():
            assert await session.scalar(select(func.count()).select_from(ai_runs)) == 0
            with pytest.raises(DBAPIError):
                async with session.begin_nested():
                    await session.execute(text("UPDATE pein.ai_runs SET latency_ms=0"))
            grants = (
                await session.execute(
                    text(
                        "SELECT has_table_privilege('pein_worker','pein.ai_runs','SELECT'), "
                        "has_table_privilege('pein_worker','pein.ai_runs','INSERT'), "
                        "has_table_privilege('anon','pein.ai_runs','SELECT')"
                    )
                )
            ).one()
            assert grants == (False, True, False)
    finally:
        await database.close()


async def test_process_metrics_require_current_platform_permission(monitored: Monitored) -> None:
    identity = monitored.identity
    token, profile = await identity.account()
    url, headers = "/v1/platform/observability", identity.headers(token)
    assert (await identity.api.get(url, headers=headers)).status_code == 403
    local_sql(
        "INSERT INTO pein.platform_user_roles(user_id,role_code) "
        f"VALUES ('{profile['id']}','SuperAdmin');"
    )
    result = await identity.api.get(url, headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()["scope"] == "current_process_since_start"
    assert result.json()["counters"]["http_requests"] >= 2
    assert "parameters" not in result.text and "postgresql" not in result.text
    local_sql(f"DELETE FROM pein.platform_user_roles WHERE user_id='{profile['id']}';")
    assert (await identity.api.get(url, headers=headers)).status_code == 403


async def test_real_worker_persists_job_link_without_reading_ai_history(
    monitored: Monitored,
) -> None:
    identity = monitored.identity
    token, organization, started = await practice(identity)
    await turn(monitored, token, organization, started["id"])
    base, headers = (
        f"/v1/organizations/{organization}/simulations/{started['id']}",
        identity.headers(token),
    )
    assert (
        await identity.api.post(base + "/end", headers=headers, json={"expected_revision": 2})
    ).status_code == 200
    requested = await identity.api.post(base + "/evaluation", headers=headers)
    assert requested.status_code == 202
    job = requested.json()["id"]
    for _ in range(40):
        history = await identity.api.get(
            f"/v1/organizations/{organization}/observability/ai-runs", headers=headers
        )
        items = [
            item for item in history.json()["items"] if item["operation"] == "post_call_evaluation"
        ]
        if items:
            break
        await asyncio.sleep(0.5)
    else:
        pytest.fail("The real worker did not persist its AI attempt")
    assert items[0]["job_id"] == job and items[0]["status"] == "success"
    settings = Settings()
    assert settings.worker_database_url is not None
    database = Database(settings.worker_database_url.get_secret_value())
    try:
        async with database.sessions() as session:
            with pytest.raises(ProgrammingError):
                await session.execute(select(ai_runs.c.id))
    finally:
        await database.close()


def measurement(name: str, values: dict[str, object]) -> None:
    print("PEIN_MEASUREMENT " + json.dumps({name: values}))
    target = os.environ.get("PEIN_TELEMETRY_MEASURE_PATH")
    if target:
        path = Path(target)
        previous = json.loads(path.read_text()) if path.exists() else {}
        previous[name] = values
        path.write_text(json.dumps(previous, indent=2), encoding="utf-8")


async def test_profile_query_measurement(monitored: Monitored) -> None:
    identity = monitored.identity
    token, _ = await identity.account()
    counts, times = [], []
    for _ in range(5):
        before = cast(dict[str, int], monitored.metrics.snapshot()["counters"]).get("db_queries", 0)
        started = perf_counter()
        response = await identity.api.get("/v1/me", headers=identity.headers(token))
        assert response.status_code == 200
        times.append((perf_counter() - started) * 1000)
        counts.append(
            cast(dict[str, int], monitored.metrics.snapshot()["counters"])["db_queries"] - before
        )
    measurement(
        "profile",
        {
            "samples": 5,
            "query_counts": counts,
            "median_ms": round(statistics.median(times), 2),
            "max_ms": round(max(times), 2),
        },
    )


async def test_context_budget_is_one_round_trip_and_resets_after_commit() -> None:
    settings, metrics = Settings(), Metrics()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value(), metrics)
    try:
        with activity_scope() as activity:
            async with database.sessions() as session, session.begin():
                started = perf_counter()
                await set_context(
                    session, **{f"qa_measure_{index}": str(index) for index in range(12)}
                )
                count = activity.queries.count
                measurement(
                    "context",
                    {
                        "settings": 12,
                        "query_count": count,
                        "duration_ms": round((perf_counter() - started) * 1000, 2),
                    },
                )
                measured_value = await session.scalar(
                    text("SELECT current_setting('app.qa_measure_11')")
                )
                assert measured_value == "11"
        async with database.sessions() as session:
            assert await session.scalar(
                text("SELECT current_setting('app.qa_measure_11',true)")
            ) in {None, ""}
        assert count == 1, "Context must be applied in a single measured round trip"
    finally:
        await database.close()


async def test_retention_is_dry_run_tenant_scoped_and_preserves_recent_events(
    monitored: Monitored,
) -> None:
    identity = monitored.identity
    token, _ = await identity.account()
    first = UUID((await identity.organization(token))["id"])
    other = UUID((await identity.organization(token))["id"])
    event = AIEvent(
        "scenario_generation",
        "fake",
        "qa-model",
        "success",
        1,
        prompt_name="qa",
        prompt_version=1,
        prompt_hash="a" * 64,
        organization_id=first,
    )
    old = replace(event, id=uuid4(), created_at=datetime.now(UTC) - timedelta(days=40))
    for item in (event, old, replace(old, id=uuid4(), organization_id=other)):
        monitored.recorder.record(item)
    await monitored.recorder.flush()
    cutoff = datetime.now(UTC) - timedelta(days=31)
    dry = await prune(Settings(), first, cutoff)
    assert dry["dry_run"] is True and dry["eligible"] == 1 and dry["deleted"] == 0
    applied = await prune(Settings(), first, cutoff, apply=True)
    assert applied["deleted"] == 1
    assert (await prune(Settings(), first, cutoff))["eligible"] == 0
    assert (await prune(Settings(), other, cutoff))["eligible"] == 1
    recent = await identity.api.get(
        f"/v1/organizations/{first}/observability/ai-runs", headers=identity.headers(token)
    )
    assert recent.json()["total"] == 1 and recent.json()["items"][0]["id"] == str(event.id)


async def test_foreign_simulation_reference_is_rejected_without_breaking_business(
    monitored: Monitored,
) -> None:
    identity = monitored.identity
    token, original, started = await practice(identity)
    other = UUID((await identity.organization(token))["id"])
    before = cast(dict[str, int], monitored.metrics.snapshot()["counters"]).get("ai_dropped", 0)
    monitored.recorder.record(
        AIEvent(
            "conversation_analysis",
            "fake",
            "qa-model",
            "success",
            1,
            prompt_name="qa",
            prompt_version=1,
            prompt_hash="a" * 64,
            organization_id=other,
            simulation_id=UUID(started["id"]),
        )
    )
    await monitored.recorder.flush()
    after = cast(dict[str, int], monitored.metrics.snapshot()["counters"])["ai_dropped"]
    assert after == before + 1
    history = await identity.api.get(
        f"/v1/organizations/{other}/observability/ai-runs", headers=identity.headers(token)
    )
    assert history.json()["total"] == 0
    unchanged = await identity.api.get(
        f"/v1/organizations/{original}/simulations/{started['id']}", headers=identity.headers(token)
    )
    assert unchanged.status_code == 200 and unchanged.json()["revision"] == 1
