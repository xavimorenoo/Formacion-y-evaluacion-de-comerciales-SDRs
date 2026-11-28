"""Best-effort bounded background writes, outside provider/business transactions."""

import asyncio
from contextlib import suppress
from dataclasses import asdict

from sqlalchemy.dialects.postgresql import insert

from app.observability.infrastructure.tables import ai_runs
from app.shared.persistence.context import set_context
from app.shared.persistence.database import Database
from app.shared.telemetry.ai import AIEvent, LoggingAIObserver
from app.shared.telemetry.errors import ErrorReport, ErrorTracker
from app.shared.telemetry.metrics import Metrics


class AIRunRecorder:
    def __init__(
        self,
        database: Database | None,
        metrics: Metrics,
        errors: ErrorTracker,
        capacity: int = 256,
    ) -> None:
        self._database, self._metrics, self._errors = database, metrics, errors
        self._queue: asyncio.Queue[AIEvent] = asyncio.Queue(maxsize=capacity)
        self._task: asyncio.Task[None] | None = None
        self._log = LoggingAIObserver()

    def start(self) -> None:
        if self._database is not None and self._task is None:
            self._task = asyncio.create_task(self._consume(), name="pein-ai-telemetry")

    def record(self, event: AIEvent) -> None:
        self._log.record(event)
        self._metrics.increment("ai_attempts")
        self._metrics.observe("ai_attempt", event.latency_ms)
        self._metrics.increment("ai_success" if event.status == "success" else "ai_unsuccessful")
        if event.organization_id is None:
            self._metrics.increment("ai_unattributed")
            return
        if self._database is None:
            self._metrics.increment("ai_persistence_disabled")
            return
        if self._task is None or self._task.done():
            self._metrics.increment("ai_dropped")
            return
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            self._metrics.increment("ai_dropped")
            self._errors.capture(ErrorReport("telemetry", "buffer_full", event.correlation_id))

    def buffer(self) -> dict[str, object]:
        return {
            "pending": self._queue.qsize(),
            "capacity": self._queue.maxsize,
            "active": self._task is not None and not self._task.done(),
        }

    async def flush(self, grace_seconds: float = 5) -> None:
        async with asyncio.timeout(grace_seconds):
            await self._queue.join()

    async def close(self) -> None:
        if self._task is None:
            return
        try:
            await self.flush()
        except TimeoutError:
            self._metrics.increment("ai_dropped", self._queue.qsize() + 1)
            self._errors.capture(ErrorReport("telemetry", "shutdown_timeout"))
        finally:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
            while not self._queue.empty():
                self._queue.get_nowait()
                self._queue.task_done()

    async def _consume(self) -> None:
        assert self._database is not None
        while True:
            event = await self._queue.get()
            try:
                async with (
                    asyncio.timeout(3),
                    self._database.sessions() as session,
                    session.begin(),
                ):
                    await set_context(session, organization_id=str(event.organization_id))
                    await session.execute(
                        insert(ai_runs).values(**asdict(event)).on_conflict_do_nothing()
                    )
                self._metrics.increment("ai_persisted")
            except asyncio.CancelledError:
                raise
            except Exception:
                self._metrics.increment("ai_dropped")
                self._errors.capture(
                    ErrorReport("telemetry", "persistence_unavailable", event.correlation_id)
                )
            finally:
                self._queue.task_done()
