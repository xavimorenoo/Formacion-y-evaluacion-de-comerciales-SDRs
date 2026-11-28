"""Process-local fixed-name counters and bounded query fingerprints, not user labels."""

import hashlib
import logging
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Lock
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.shared.telemetry.context import current_activity


@dataclass(slots=True)
class Timing:
    count: int = 0
    total_ms: float = 0
    max_ms: float = 0

    def add(self, milliseconds: float) -> None:
        self.count += 1
        self.total_ms += milliseconds
        self.max_ms = max(self.max_ms, milliseconds)

    def snapshot(self) -> dict[str, int | float]:
        return {
            "count": self.count,
            "total_ms": round(self.total_ms, 3),
            "mean_ms": round(self.total_ms / self.count, 3) if self.count else 0,
            "max_ms": round(self.max_ms, 3),
        }


class Metrics:
    def __init__(self) -> None:
        self._lock = Lock()
        self._counts: Counter[str] = Counter()
        self._timings: dict[str, Timing] = {}
        self._queries: dict[str, Timing] = {}
        self._started = datetime.now(UTC).isoformat()

    def increment(self, name: str, amount: int = 1) -> None:
        with self._lock:
            # Internal callers use fixed names. Even a faulty exporter cannot grow labels forever.
            if name not in self._counts and len(self._counts) >= 128:
                name = "other"
            self._counts[name] += amount

    def observe(self, name: str, milliseconds: float) -> None:
        with self._lock:
            if name not in self._timings and len(self._timings) >= 64:
                name = "other"
            self._timings.setdefault(name, Timing()).add(max(0, milliseconds))

    def query(self, statement: str, milliseconds: float, failed: bool = False) -> None:
        fingerprint = hashlib.sha256(statement.encode()).hexdigest()[:16]
        with self._lock:
            if fingerprint not in self._queries and len(self._queries) >= 64:
                fingerprint = "other"
            self._queries.setdefault(fingerprint, Timing()).add(milliseconds)
            self._counts["db_queries"] += 1
            self._counts["db_errors"] += int(failed)
        activity = current_activity.get()
        if activity:
            activity.queries.count += 1
            activity.queries.milliseconds += milliseconds
        if milliseconds >= 250:
            logging.getLogger("pein.database").warning(
                "db.query.slow",
                extra={"query_fingerprint": fingerprint, "duration_ms": round(milliseconds, 3)},
            )

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "scope": "current_process_since_start",
                "started_at": self._started,
                "counters": dict(self._counts),
                "timings": {key: value.snapshot() for key, value in self._timings.items()},
                "queries": {key: value.snapshot() for key, value in self._queries.items()},
            }


def instrument_database(engine: Engine, metrics: Metrics) -> None:
    # SQLAlchemy asyncio exposes synchronous events on sync_engine. No SQL/parameters are logged.
    from time import perf_counter

    def before(
        connection: Any, cursor: Any, statement: str, parameters: Any, context: Any, many: bool
    ) -> None:
        context.pein_query_started = perf_counter()

    def finish(context: Any, statement: str, failed: bool) -> None:
        started = getattr(context, "pein_query_started", None)
        if started is not None:
            context.pein_query_started = None
            metrics.query(statement, (perf_counter() - started) * 1000, failed)

    def after(
        connection: Any, cursor: Any, statement: str, parameters: Any, context: Any, many: bool
    ) -> None:
        finish(context, statement, False)

    def failure(context: Any) -> None:
        if context.execution_context is not None:
            finish(context.execution_context, context.statement or "", True)

    event.listen(engine, "before_cursor_execute", before)
    event.listen(engine, "after_cursor_execute", after)
    event.listen(engine, "handle_error", failure)
