"""Attempt metadata only: never prompts, responses, audio or credentials."""

import logging
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Protocol, TypedDict
from uuid import UUID, uuid4

from app.shared.telemetry.context import current_activity


@dataclass(frozen=True, slots=True)
class AIEvent:
    operation: str
    provider: str
    model: str
    status: str
    latency_ms: int
    attempt: int = 1
    prompt_name: str | None = None
    prompt_version: int | None = None
    prompt_hash: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: float | None = None
    currency: str | None = None
    organization_id: UUID | None = None
    simulation_id: UUID | None = None
    branch_id: UUID | None = None
    command_id: UUID | None = None
    job_id: UUID | None = None
    correlation_id: UUID | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class AIObserver(Protocol):
    def record(self, event: AIEvent) -> None: ...


def notify(observer: AIObserver, event: AIEvent) -> None:
    try:
        observer.record(event)
    except Exception:
        # An exporter must never turn a successful provider response into a failed business action.
        logging.getLogger("pein.telemetry").error("telemetry.observer.failed")


class AIReferences(TypedDict):
    correlation_id: UUID | None
    job_id: UUID | None
    organization_id: UUID | None
    simulation_id: UUID | None
    branch_id: UUID | None
    command_id: UUID | None


def references(reference: tuple[tuple[str, str], ...] = ()) -> AIReferences:
    activity = current_activity.get()
    result: AIReferences = {
        "correlation_id": activity.correlation_id if activity else None,
        "job_id": activity.job_id if activity else None,
        "organization_id": activity.organization_id if activity else None,
        "simulation_id": activity.simulation_id if activity else None,
        "branch_id": None,
        "command_id": None,
    }
    supplied = dict(reference)

    def identifier(key: str, fallback: UUID | None) -> UUID | None:
        try:
            return UUID(supplied[key]) if key in supplied else fallback
        except (ValueError, TypeError, AttributeError):
            return fallback

    result["organization_id"] = identifier("organization_id", result["organization_id"])
    result["simulation_id"] = identifier("simulation_id", result["simulation_id"])
    result["branch_id"] = identifier("branch_id", None)
    result["command_id"] = identifier("command_id", None)
    return result


class LoggingAIObserver:
    def record(self, event: AIEvent) -> None:
        values = asdict(event)
        values.pop("created_at")
        values["ai_run_id"] = values.pop("id")
        logging.getLogger("pein.ai").info("ai.attempt", extra=values)
