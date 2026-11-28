from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import and_, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.learning.domain.models import (
    GreatMoment,
    LearningFilters,
    LearningOptions,
    MomentDraft,
    MomentPage,
    MomentStatus,
    ReplayPage,
    ReplaySummary,
    SharedReplay,
)
from app.learning.infrastructure.tables import moments, replays
from app.shared.errors import Conflict

replay_adapter = TypeAdapter(SharedReplay)


class SqlLearning:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_replay(self, organization: UUID, replay: UUID) -> SharedReplay | None:
        row = (
            (
                await self._session.execute(
                    select(replays).where(
                        replays.c.organization_id == organization, replays.c.id == replay
                    )
                )
            )
            .mappings()
            .first()
        )
        return self._replay(dict(row)) if row else None

    async def active_replay(self, organization: UUID, simulation: UUID) -> SharedReplay | None:
        row = (
            (
                await self._session.execute(
                    select(replays).where(
                        replays.c.organization_id == organization,
                        replays.c.simulation_id == simulation,
                        replays.c.revoked_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        return self._replay(dict(row)) if row else None

    @staticmethod
    def _replay(row: dict[str, Any]) -> SharedReplay:
        data = row["payload"]
        data["summary"] = {key: value for key, value in row.items() if key != "payload"}
        return replay_adapter.validate_python(data)

    async def add_replay(self, replay: SharedReplay) -> None:
        await self._session.execute(
            insert(replays).values(
                **asdict(replay.summary), payload=replay_adapter.dump_python(replay, mode="json")
            )
        )

    async def revoke_replay(self, organization: UUID, replay: UUID, at: datetime) -> None:
        await self._session.execute(
            update(replays)
            .where(
                replays.c.organization_id == organization,
                replays.c.id == replay,
                replays.c.revoked_at.is_(None),
            )
            .values(revoked_at=at)
        )

    async def replays(self, organization: UUID, search: str, page: int) -> ReplayPage:
        predicate = and_(
            replays.c.organization_id == organization,
            replays.c.revoked_at.is_(None),
            replays.c.title.icontains(search, autoescape=True),
        )
        total = await self._session.scalar(
            select(func.count()).select_from(replays).where(predicate)
        )
        rows = (
            await self._session.execute(
                select(*(column for column in replays.c if column.name != "payload"))
                .where(predicate)
                .order_by(replays.c.published_at.desc(), replays.c.id.desc())
                .limit(12)
                .offset((page - 1) * 12)
            )
        ).mappings()
        return ReplayPage(
            tuple(TypeAdapter(ReplaySummary).validate_python(dict(row)) for row in rows),
            total or 0,
            page,
        )

    @staticmethod
    def _moment(row: dict[str, Any]) -> GreatMoment:
        row["draft"] = TypeAdapter(MomentDraft).validate_python(
            {key: row.pop(key) for key in ("title", "explanation", "spin", "objection")}
        )
        return TypeAdapter(GreatMoment).validate_python(row)

    async def get_moment(self, organization: UUID, moment: UUID) -> GreatMoment | None:
        row = (
            (
                await self._session.execute(
                    select(moments).where(
                        moments.c.organization_id == organization, moments.c.id == moment
                    )
                )
            )
            .mappings()
            .first()
        )
        return self._moment(dict(row)) if row else None

    async def add_moment(self, moment: GreatMoment) -> None:
        values = asdict(moment)
        values.update(values.pop("draft"))
        await self._session.execute(insert(moments).values(**values))

    async def change_moment(
        self,
        organization: UUID,
        moment: UUID,
        revision: int,
        status: MomentStatus,
        actor: UUID,
        at: datetime,
    ) -> None:
        values: dict[str, Any] = {"status": status, "revision": revision + 1}
        if status is MomentStatus.PUBLISHED:
            values.update(confirmed_by=actor, confirmed_at=at)
        result = await self._session.execute(
            update(moments)
            .where(
                moments.c.organization_id == organization,
                moments.c.id == moment,
                moments.c.revision == revision,
            )
            .values(**values)
            .returning(moments.c.id)
        )
        if result.scalar_one_or_none() is None:
            raise Conflict("El momento cambió. Actualiza la biblioteca.")

    @staticmethod
    def _visible(organization: UUID) -> Any:
        return and_(
            moments.c.organization_id == organization,
            replays.c.revoked_at.is_(None),
            moments.c.organization_id == replays.c.organization_id,
            moments.c.replay_id == replays.c.id,
        )

    async def moments(self, organization: UUID, filters: LearningFilters) -> MomentPage:
        predicate = and_(
            self._visible(organization),
            moments.c.status == filters.status,
            (
                moments.c.title.icontains(filters.search, autoescape=True)
                | moments.c.quote.icontains(filters.search, autoescape=True)
            ),
        )
        for field in ("spin", "objection", "industry", "persona", "product"):
            value = getattr(filters, field)
            if value is not None:
                predicate = and_(predicate, moments.c[field] == value)
        joined = moments.join(
            replays,
            and_(
                moments.c.organization_id == replays.c.organization_id,
                moments.c.replay_id == replays.c.id,
            ),
        )
        total = await self._session.scalar(
            select(func.count()).select_from(joined).where(predicate)
        )
        rows = (
            await self._session.execute(
                select(moments)
                .select_from(joined)
                .where(predicate)
                .order_by(moments.c.created_at.desc(), moments.c.id.desc())
                .limit(12)
                .offset((filters.page - 1) * 12)
            )
        ).mappings()
        return MomentPage(tuple(self._moment(dict(row)) for row in rows), total or 0, filters.page)

    async def options(self, organization: UUID) -> LearningOptions:
        options: list[tuple[str, ...]] = []
        for name in ("industry", "persona", "product", "objection"):
            column = moments.c[name]
            values = await self._session.scalars(
                select(column)
                .select_from(
                    moments.join(
                        replays,
                        and_(
                            moments.c.organization_id == replays.c.organization_id,
                            moments.c.replay_id == replays.c.id,
                        ),
                    )
                )
                .where(
                    self._visible(organization),
                    moments.c.status == MomentStatus.PUBLISHED,
                    column.is_not(None),
                )
                .distinct()
                .order_by(column)
                .limit(200)
            )
            options.append(tuple(values))
        return LearningOptions(*options)
