from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from uuid import UUID, uuid4


@dataclass(slots=True)
class QueryTotals:
    count: int = 0
    milliseconds: float = 0


@dataclass(frozen=True, slots=True)
class Activity:
    correlation_id: UUID = field(default_factory=uuid4)
    job_id: UUID | None = None
    organization_id: UUID | None = None
    simulation_id: UUID | None = None
    queries: QueryTotals = field(default_factory=QueryTotals)


current_activity: ContextVar[Activity | None] = ContextVar("pein_activity", default=None)


@contextmanager
def activity_scope(
    *,
    correlation_id: UUID | None = None,
    job_id: UUID | None = None,
    organization_id: UUID | None = None,
    simulation_id: UUID | None = None,
) -> Iterator[Activity]:
    parent = current_activity.get() or Activity()
    activity = replace(
        parent,
        correlation_id=correlation_id or parent.correlation_id,
        job_id=job_id or parent.job_id,
        organization_id=organization_id or parent.organization_id,
        simulation_id=simulation_id or parent.simulation_id,
    )
    token = current_activity.set(activity)
    try:
        yield activity
    finally:
        current_activity.reset(token)
