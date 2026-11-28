import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import cast
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import httpx
import pytest
from starlette.types import Message, Receive, Scope, Send

from app.ai.infrastructure.compatible import OpenAICompatibleLLMAdapter
from app.ai.infrastructure.fake import FakeStructuredLLMAdapter
from app.bootstrap.logging import JsonFormatter
from app.bootstrap.settings import Settings
from app.bootstrap.telemetry_maintenance import prune
from app.evaluations.application.ports import (
    EvaluationJob,
    EvaluationWorkRepository,
    JobStatus,
    SemanticEvaluationPort,
)
from app.evaluations.application.workflow import EvaluationWorkSession, run_evaluation
from app.observability.infrastructure.writer import AIRunRecorder
from app.scenarios.application.ports import ScenarioRepository
from app.shared.errors import InvalidInput
from app.shared.http.request_context import RequestContextMiddleware
from app.shared.http.socket_telemetry import SocketTelemetryMiddleware
from app.shared.persistence.database import Database
from app.shared.telemetry.ai import AIEvent, AIReferences, references
from app.shared.telemetry.context import activity_scope, current_activity
from app.shared.telemetry.errors import ErrorReport, LoggingErrorTracker
from app.shared.telemetry.metrics import Metrics
from app.simulations.application.ports import SimulationRepository
from tests.test_llm_provider import envelope, is_probe, request


class Events:
    def __init__(self) -> None:
        self.events: list[AIEvent] = []

    def record(self, event: AIEvent) -> None:
        self.events.append(event)


class Errors:
    def __init__(self) -> None:
        self.reports: list[ErrorReport] = []

    def capture(self, report: ErrorReport) -> None:
        self.reports.append(report)


async def test_retry_probe_usage_and_tenant_correlation_are_individual_attempts() -> None:
    events, calls, organization = Events(), 0, uuid4()

    def serve(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 2:
            return httpx.Response(503, text="private-provider-body")
        return httpx.Response(
            200, json=envelope({"supported": True} if is_probe(req) else {"facts": []})
        )

    with activity_scope() as activity:
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            provider = OpenAICompatibleLLMAdapter(
                client,
                base_url="https://provider.invalid/v1",
                model="qa-model",
                observer=events,
                retry_delay=0,
            )
            result = await provider.complete(
                replace(request(), reference=(("organization_id", str(organization)),))
            )
    assert result.attempts == 2
    assert [item.status for item in events.events] == ["success", "transient", "success"]
    assert [item.attempt for item in events.events] == [1, 1, 2]
    assert len({item.id for item in events.events}) == 3
    assert all(
        item.organization_id == organization and item.correlation_id == activity.correlation_id
        for item in events.events
    )
    assert events.events[0].operation == "capability_probe"
    assert events.events[1].input_tokens is None and events.events[1].cost is None
    assert events.events[-1].input_tokens == 12 and events.events[-1].output_tokens == 8


async def test_exporter_failure_never_changes_a_successful_provider_result(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Broken:
        def record(self, event: AIEvent) -> None:
            raise RuntimeError("private-exporter-error")

    provider = FakeStructuredLLMAdapter([{"supported": True}], observer=Broken())
    with caplog.at_level(logging.ERROR, logger="pein.telemetry"):
        result = await provider.complete(request())
    assert result.data == {"supported": True}
    logs = " ".join(JsonFormatter().format(record) for record in caplog.records)
    assert "telemetry.observer.failed" in logs and "private-exporter-error" not in logs


async def test_context_isolation_survives_concurrent_tasks_and_nested_scopes() -> None:
    async def operation(organization: UUID) -> AIReferences:
        with activity_scope(organization_id=organization):
            await asyncio.sleep(0)
            with activity_scope(simulation_id=uuid4()):
                await asyncio.sleep(0)
                return references()

    first, second = uuid4(), uuid4()
    one, two = await asyncio.gather(operation(first), operation(second))
    assert one["organization_id"] == first and two["organization_id"] == second
    assert one["correlation_id"] != two["correlation_id"]
    assert current_activity.get() is None


async def test_full_or_failed_buffer_drops_metadata_without_leaking_or_blocking(
    caplog: pytest.LogCaptureFixture,
) -> None:
    metrics, errors = Metrics(), Errors()
    database = Mock(spec=Database)
    database.sessions = Mock(side_effect=RuntimeError("private-database-error"))
    recorder = AIRunRecorder(cast(Database, database), metrics, errors, capacity=1)
    recorder.start()
    event = AIEvent(
        "scenario_generation", "fake", "qa-model", "success", 1, organization_id=uuid4()
    )
    with caplog.at_level(logging.INFO, logger="pein.ai"):
        recorder.record(event)
        recorder.record(replace(event, id=uuid4()))
        await recorder.flush()
        await recorder.close()
    snapshot = metrics.snapshot()
    assert cast(dict[str, int], snapshot["counters"])["ai_dropped"] == 2
    assert recorder.buffer()["pending"] == 0 and recorder.buffer()["active"] is False
    assert {report.code for report in errors.reports} == {"buffer_full", "persistence_unavailable"}
    assert "private-database-error" not in " ".join(
        JsonFormatter().format(record) for record in caplog.records
    )


def test_query_fingerprints_and_cardinality_are_bounded_and_hide_statement_values() -> None:
    metrics = Metrics()
    with activity_scope() as activity:
        for index in range(200):
            metrics.query(f"SELECT 'private-sql-value-{index}'", 0.5, index == 0)
        assert activity.queries.count == 200
    snapshot = metrics.snapshot()
    assert len(cast(dict[str, object], snapshot["queries"])) == 65
    assert cast(dict[str, int], snapshot["counters"])["db_errors"] == 1
    assert "private-sql-value" not in json.dumps(snapshot)


async def test_socket_monitor_records_counts_not_frame_contents(
    caplog: pytest.LogCaptureFixture,
) -> None:
    metrics, errors = Metrics(), Errors()
    outgoing: list[Message] = []
    incoming: asyncio.Queue[Message] = asyncio.Queue()
    await incoming.put({"type": "websocket.connect"})
    await incoming.put({"type": "websocket.receive", "text": "private-frame-and-token"})

    async def application(scope: Scope, receive: Receive, send: Send) -> None:
        await receive()
        await send({"type": "websocket.accept"})
        await receive()
        await send({"type": "websocket.send", "text": "private-answer"})
        await send({"type": "websocket.close", "code": 1000})

    async def send(message: Message) -> None:
        outgoing.append(message)

    with caplog.at_level(logging.INFO, logger="pein.websocket"):
        await SocketTelemetryMiddleware(application, metrics, errors)(
            {"type": "websocket", "path": "/secret-path"}, incoming.get, send
        )
    counters = cast(dict[str, int], metrics.snapshot()["counters"])
    assert counters["ws_active"] == 0 and counters["ws_closed"] == 1
    assert counters["ws_frames_received"] == 1 and counters["ws_frames_sent"] == 1
    assert counters["ws_bytes_received"] == len("private-frame-and-token")
    logs = " ".join(JsonFormatter().format(record) for record in caplog.records)
    assert all(secret not in logs for secret in ("private-frame", "private-answer", "/secret-path"))
    assert not errors.reports and outgoing[-1]["code"] == 1000


def test_error_tracker_has_no_exception_or_private_payload_fields(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR, logger="pein.errors"), activity_scope() as activity:
        LoggingErrorTracker().capture(
            ErrorReport("job", "evaluation_unavailable", activity.correlation_id)
        )
    payload = json.loads(JsonFormatter().format(caplog.records[-1]))
    assert payload["error_code"] == "evaluation_unavailable"
    assert payload["correlation_id"] == str(activity.correlation_id)
    assert not ({"exception", "traceback", "body", "headers", "token"} & payload.keys())


@pytest.mark.parametrize("before", [datetime.now(UTC) - timedelta(days=1), datetime(2020, 1, 1)])
async def test_retention_rejects_recent_or_ambiguous_cutoff_before_connecting(
    before: datetime,
) -> None:
    with pytest.raises(InvalidInput):
        await prune(Settings(_env_file=None, environment="test"), uuid4(), before, apply=True)


async def test_client_disconnect_is_not_reported_as_server_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    metrics, errors = Metrics(), Errors()
    outgoing: list[Message] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        assert (await receive())["type"] == "http.disconnect"

    async def receive() -> Message:
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        outgoing.append(message)

    with caplog.at_level(logging.INFO, logger="pein.http"):
        await RequestContextMiddleware(app, metrics, errors)(
            {"type": "http", "path": "/v1/test", "method": "GET", "headers": []}, receive, send
        )
    completed = [
        record for record in caplog.records if record.getMessage() == "http.request.completed"
    ]
    assert completed[-1].__dict__["status_code"] == 499
    assert not outgoing and not errors.reports
    assert cast(dict[str, int], metrics.snapshot()["counters"]).get("http_server_errors", 0) == 0


async def test_source_conflict_is_terminal_for_job_telemetry_without_calling_provider() -> None:
    now = datetime.now(UTC)
    job = EvaluationJob(
        uuid4(), uuid4(), uuid4(), uuid4(), uuid4(), 1, 1, JobStatus.RUNNING, 1, now, now
    )
    jobs = AsyncMock(spec=EvaluationWorkRepository)
    jobs.claim.return_value = job
    simulations = AsyncMock(spec=SimulationRepository)
    simulations.replay.return_value = None
    scenarios = AsyncMock(spec=ScenarioRepository)
    scenarios.get_version.return_value = None
    semantic = AsyncMock(spec=SemanticEvaluationPort)

    @asynccontextmanager
    async def transaction() -> AsyncIterator[EvaluationWorkSession]:
        yield EvaluationWorkSession(
            cast(EvaluationWorkRepository, jobs),
            cast(SimulationRepository, simulations),
            cast(ScenarioRepository, scenarios),
        )

    outcome = await run_evaluation(
        transaction, cast(SemanticEvaluationPort, semantic), job.id, lambda: now
    )
    jobs.fail.assert_awaited_once_with(job, "SOURCE_CONFLICT", now)
    semantic.evaluate.assert_not_awaited()
    assert outcome.status == "failed" and outcome.attempt == 1
