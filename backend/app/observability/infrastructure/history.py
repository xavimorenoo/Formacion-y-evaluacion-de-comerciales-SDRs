from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.observability.application.history import RunPage, UsageGroup
from app.observability.infrastructure.tables import ai_runs
from app.shared.telemetry.ai import AIEvent


class SqlAIHistory:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def runs(
        self, organization: UUID, start: datetime, end: datetime, limit: int, offset: int
    ) -> RunPage:
        predicate = (
            ai_runs.c.organization_id == organization,
            ai_runs.c.created_at >= start,
            ai_runs.c.created_at < end,
        )
        total = await self._session.scalar(
            select(func.count()).select_from(ai_runs).where(*predicate)
        )
        rows = (
            (
                await self._session.execute(
                    select(ai_runs)
                    .where(*predicate)
                    .order_by(ai_runs.c.created_at.desc(), ai_runs.c.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .mappings()
            .all()
        )
        return RunPage(int(total or 0), tuple(AIEvent(**row) for row in rows))

    async def usage(
        self, organization: UUID, start: datetime, end: datetime
    ) -> tuple[UsageGroup, ...]:
        columns = (
            ai_runs.c.operation,
            ai_runs.c.provider,
            ai_runs.c.model,
            ai_runs.c.status,
            ai_runs.c.currency,
        )
        rows = (
            (
                await self._session.execute(
                    select(
                        *columns,
                        func.count().label("runs"),
                        func.avg(ai_runs.c.latency_ms).label("mean_latency_ms"),
                        func.sum(ai_runs.c.input_tokens).label("input_tokens"),
                        func.sum(ai_runs.c.output_tokens).label("output_tokens"),
                        func.sum(ai_runs.c.cost).label("cost"),
                        func.count(ai_runs.c.input_tokens).label("known_input_runs"),
                        func.count(ai_runs.c.output_tokens).label("known_output_runs"),
                        func.count(ai_runs.c.cost).label("known_cost_runs"),
                    )
                    .where(
                        ai_runs.c.organization_id == organization,
                        ai_runs.c.created_at >= start,
                        ai_runs.c.created_at < end,
                    )
                    .group_by(*columns)
                    .order_by(*columns)
                    .limit(201)
                )
            )
            .mappings()
            .all()
        )
        result = []
        for row in rows:
            values = dict(row)
            values["mean_latency_ms"] = float(values["mean_latency_ms"])
            for key in ("input_tokens", "output_tokens"):
                values[key] = int(values[key]) if values[key] is not None else None
            result.append(UsageGroup(**values))
        return tuple(result)
