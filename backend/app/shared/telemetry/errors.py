"""Replaceable error tracker accepts safe codes, never exception objects."""

import logging
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ErrorReport:
    source: Literal["http", "websocket", "job", "telemetry"]
    code: str
    correlation_id: UUID | None = None


class ErrorTracker(Protocol):
    def capture(self, report: ErrorReport) -> None: ...


class LoggingErrorTracker:
    def capture(self, report: ErrorReport) -> None:
        logging.getLogger("pein.errors").error(
            "error.captured",
            extra={
                "source": report.source,
                "error_code": report.code,
                "correlation_id": report.correlation_id,
            },
        )
