"""Minimal structured logging without request bodies or credentials."""

import json
import logging
from datetime import UTC, datetime
from logging.config import dictConfig
from uuid import UUID

from app.shared.telemetry.context import current_activity


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "schema_version": 1,
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in (
            "request_id",
            "method",
            "path",
            "status_code",
            "duration_ms",
            "operation",
            "provider",
            "model",
            "prompt_name",
            "prompt_version",
            "prompt_hash",
            "attempt",
            "status",
            "latency_ms",
            "input_tokens",
            "output_tokens",
            "cost",
            "currency",
            "organization_id",
            "simulation_id",
            "branch_id",
            "command_id",
            "ai_run_id",
            "correlation_id",
            "job_id",
            "error_code",
            "source",
            "query_count",
            "db_duration_ms",
            "query_fingerprint",
            "close_code",
            "frames_received",
            "frames_sent",
            "bytes_received",
            "bytes_sent",
            "accepted",
            "job_name",
            "queue_wait_ms",
            "jobs_dispatched",
        ):
            value: object = getattr(record, key, None)
            if value is not None:
                entry[key] = str(value) if isinstance(value, UUID) else value
        activity = current_activity.get()
        if activity:
            entry.setdefault("correlation_id", str(activity.correlation_id))
            if activity.job_id:
                entry.setdefault("job_id", str(activity.job_id))
        return json.dumps(entry, ensure_ascii=False)


def configure_logging() -> None:
    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"json": {"()": JsonFormatter}},
            "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
            "loggers": {"pein": {"level": "INFO", "handlers": ["console"], "propagate": False}},
        }
    )
