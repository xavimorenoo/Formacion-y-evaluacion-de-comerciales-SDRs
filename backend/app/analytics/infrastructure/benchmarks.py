"""Read only, own-participant projection; never opens team or voice permissions."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.domain.benchmarks import BenchmarkEntry, BenchmarkVersion
from app.analytics.domain.models import DashboardFilter
from app.analytics.infrastructure.read_models import attempt_from_row, attempt_query
from app.analytics.infrastructure.repository import SqlParticipantAnalytics
from app.organizations.domain.models import OrganizationContext
from app.scenarios.infrastructure.tables import scenario_versions as versions
from app.scenarios.infrastructure.tables import scenarios
from app.simulations.infrastructure.tables import (
    simulation_branches as branches,
)
from app.simulations.infrastructure.tables import (
    simulation_events as events,
)
from app.simulations.infrastructure.tables import (
    simulation_turns as turns,
)
from app.simulations.infrastructure.tables import (
    simulations,
)
from app.voice.infrastructure.tables import voice_segments as audio


class SqlBenchmarks:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._participant: UUID | None = None

    async def set_context(self, context: OrganizationContext) -> None:
        await SqlParticipantAnalytics(self._session).set_context(context)
        from app.organizations.infrastructure.tables import memberships

        self._participant = await self._session.scalar(
            select(memberships.c.id).where(
                memberships.c.organization_id == context.organization_id,
                memberships.c.user_id == context.user_id,
                memberships.c.active,
            )
        )

    async def versions(self, organization: UUID) -> tuple[BenchmarkVersion, ...]:
        rows = (
            await self._session.execute(
                select(
                    versions.c.id,
                    versions.c.scenario_id,
                    scenarios.c.title,
                    versions.c.version_number,
                    scenarios.c.archived_at,
                    func.count(simulations.c.id).label("total"),
                )
                .select_from(
                    simulations.join(
                        versions,
                        and_(
                            versions.c.organization_id == simulations.c.organization_id,
                            versions.c.id == simulations.c.scenario_version_id,
                        ),
                    ).join(
                        scenarios,
                        and_(
                            scenarios.c.organization_id == versions.c.organization_id,
                            scenarios.c.id == versions.c.scenario_id,
                        ),
                    )
                )
                .where(
                    simulations.c.organization_id == organization,
                    simulations.c.participant_membership_id == self._participant,
                )
                .group_by(
                    versions.c.id,
                    versions.c.scenario_id,
                    scenarios.c.title,
                    versions.c.version_number,
                    scenarios.c.archived_at,
                )
                .order_by(func.max(simulations.c.started_at).desc(), versions.c.id)
                .limit(100)
            )
        ).mappings()
        return tuple(
            BenchmarkVersion(
                r["id"],
                r["scenario_id"],
                r["title"],
                r["version_number"],
                r["archived_at"] is None,
                r["total"],
            )
            for r in rows
        )

    async def version(self, organization: UUID, version: UUID) -> BenchmarkVersion | None:
        row = (
            await self._session.execute(
                select(
                    versions.c.id,
                    versions.c.scenario_id,
                    versions.c.version_number,
                    scenarios.c.title,
                    scenarios.c.archived_at,
                )
                .select_from(
                    versions.join(
                        scenarios,
                        and_(
                            scenarios.c.organization_id == versions.c.organization_id,
                            scenarios.c.id == versions.c.scenario_id,
                        ),
                    )
                )
                .where(versions.c.organization_id == organization, versions.c.id == version)
            )
        ).first()
        return (
            BenchmarkVersion(
                row.id, row.scenario_id, row.title, row.version_number, row.archived_at is None
            )
            if row
            else None
        )

    def _query(self, organization: UUID, version: UUID) -> Select[Any]:
        return (
            attempt_query(
                organization,
                DashboardFilter(
                    datetime(1970, 1, 1, tzinfo=UTC), datetime.now(UTC) + timedelta(days=1)
                ),
                simulations.c.participant_membership_id == self._participant,
            )
            .where(simulations.c.scenario_version_id == version)
            .add_columns(simulations.c.engine_version, simulations.c.coach_mode)
        )

    async def count(self, organization: UUID, version: UUID) -> int:
        return int(
            await self._session.scalar(
                select(func.count()).select_from(self._query(organization, version).subquery())
            )
            or 0
        )

    async def entries(
        self, organization: UUID, version: UUID, limit: int, offset: int = 0
    ) -> tuple[BenchmarkEntry, ...]:
        rows = (
            (
                await self._session.execute(
                    self._query(organization, version)
                    .order_by(simulations.c.started_at.desc(), simulations.c.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .mappings()
            .all()
        )
        if not rows:
            return ()
        ids = tuple(row["simulation_id"] for row in rows)
        # Same effective-prefix bounds as domain.lineage, projected without loading transcript.
        lineage = (
            select(
                branches.c.simulation_id,
                branches.c.id,
                branches.c.parent_branch_id,
                branches.c.inherited_turn_index,
                branches.c.inherited_event_sequence,
                simulations.c.turn_index.label("turn_limit"),
                simulations.c.event_sequence.label("event_limit"),
            )
            .select_from(
                branches.join(
                    simulations,
                    and_(
                        branches.c.organization_id == simulations.c.organization_id,
                        branches.c.simulation_id == simulations.c.id,
                        branches.c.id == simulations.c.active_branch_id,
                    ),
                )
            )
            .where(branches.c.organization_id == organization, branches.c.simulation_id.in_(ids))
            .cte("benchmark_lineage", recursive=True)
        )
        lineage = lineage.union_all(
            select(
                branches.c.simulation_id,
                branches.c.id,
                branches.c.parent_branch_id,
                branches.c.inherited_turn_index,
                branches.c.inherited_event_sequence,
                func.least(lineage.c.turn_limit, lineage.c.inherited_turn_index),
                func.least(lineage.c.event_limit, lineage.c.inherited_event_sequence),
            )
            .join(
                lineage,
                and_(
                    branches.c.simulation_id == lineage.c.simulation_id,
                    branches.c.id == lineage.c.parent_branch_id,
                ),
            )
            .where(branches.c.organization_id == organization)
        )
        covered = (
            await self._session.execute(
                select(
                    turns.c.simulation_id,
                    func.count(func.distinct(turns.c.id)).label("total"),
                    func.count(func.distinct(turns.c.id))
                    .filter(audio.c.id.is_not(None))
                    .label("spoken"),
                    func.array_agg(
                        func.distinct(
                            audio.c.speaker + ":" + audio.c.provider + ":" + audio.c.model
                        )
                    ).label("profiles"),
                )
                .select_from(
                    turns.join(
                        lineage,
                        and_(
                            turns.c.simulation_id == lineage.c.simulation_id,
                            turns.c.branch_id == lineage.c.id,
                            turns.c.turn_index <= lineage.c.turn_limit,
                        ),
                    ).outerjoin(
                        audio,
                        and_(
                            audio.c.organization_id == turns.c.organization_id,
                            audio.c.simulation_id == turns.c.simulation_id,
                            audio.c.branch_id == turns.c.branch_id,
                            or_(
                                audio.c.turn_id == turns.c.id,
                                and_(
                                    audio.c.speaker == "SDR",
                                    turns.c.speaker == "SDR",
                                    audio.c.command_id == turns.c.command_id,
                                ),
                            ),
                        ),
                    )
                )
                .where(turns.c.organization_id == organization)
                .group_by(turns.c.simulation_id)
            )
        ).all()
        voice = {
            r.simulation_id: (
                "TEXT" if not r.spoken else "VOICE" if r.spoken == r.total else "MIXED",
                tuple(sorted(p for p in r.profiles if p)),
            )
            for r in covered
        }
        analysis = (
            await self._session.execute(
                select(events.c.simulation_id, events.c.details)
                .join(
                    lineage,
                    and_(
                        events.c.simulation_id == lineage.c.simulation_id,
                        events.c.branch_id == lineage.c.id,
                        events.c.sequence <= lineage.c.event_limit,
                    ),
                )
                .where(
                    events.c.organization_id == organization, events.c.event_type == "TURN_ANALYZED"
                )
            )
        ).all()
        profiles: dict[UUID, set[str]] = {}
        for row in analysis:
            profile = {
                key: row.details.get(key)
                for key in (
                    "analysis_version",
                    "provider",
                    "model",
                    "prompt_name",
                    "prompt_version",
                    "prompt_hash",
                )
            }
            profiles.setdefault(row.simulation_id, set()).add(json.dumps(profile, sort_keys=True))
        return tuple(
            BenchmarkEntry(
                attempt_from_row(row),
                row["engine_version"],
                row["coach_mode"],
                voice.get(row["simulation_id"], ("TEXT", ()))[0],
                voice.get(row["simulation_id"], ("TEXT", ()))[1],
                tuple(sorted(profiles.get(row["simulation_id"], ()))),
            )
            for row in rows
        )
