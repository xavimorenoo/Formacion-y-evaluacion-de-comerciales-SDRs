"""Explicit tenant predicates, plus the parent simulation's owner RLS context."""

from dataclasses import asdict
from typing import Any, cast
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.errors import Conflict
from app.simulations.infrastructure.tables import simulation_turns
from app.voice.domain.models import VoiceSegment
from app.voice.domain.timings import TurnAudioTiming
from app.voice.infrastructure.tables import voice_segments


class SqlVoiceSegments:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def timings(
        self, organization: UUID, simulation: UUID, turns: tuple[UUID, ...]
    ) -> tuple[TurnAudioTiming, ...]:
        if not turns:
            return ()
        linked = and_(
            simulation_turns.c.organization_id == voice_segments.c.organization_id,
            simulation_turns.c.simulation_id == voice_segments.c.simulation_id,
            simulation_turns.c.branch_id == voice_segments.c.branch_id,
            or_(
                simulation_turns.c.id == voice_segments.c.turn_id,
                and_(
                    voice_segments.c.speaker == "SDR",
                    simulation_turns.c.speaker == "SDR",
                    simulation_turns.c.command_id == voice_segments.c.command_id,
                ),
            ),
        )
        rows = await self._session.execute(
            select(
                simulation_turns.c.id,
                voice_segments.c.speaker,
                voice_segments.c.duration_ms,
                voice_segments.c.provider,
            )
            .select_from(voice_segments.join(simulation_turns, linked))
            .where(
                voice_segments.c.organization_id == organization,
                voice_segments.c.simulation_id == simulation,
                simulation_turns.c.id.in_(turns),
            )
        )
        return tuple(
            TurnAudioTiming(row.id, row.speaker, row.duration_ms, row.provider == "fake")
            for row in rows
        )

    async def count_captures(self, organization: UUID, simulation: UUID) -> int:
        value = await self._session.scalar(
            select(func.count())
            .select_from(voice_segments)
            .where(
                voice_segments.c.organization_id == organization,
                voice_segments.c.simulation_id == simulation,
                voice_segments.c.speaker == "SDR",
            )
        )
        return value or 0

    async def add(self, segment: VoiceSegment) -> None:
        # Replays of speech are transient; keep only the first generation's metadata.
        await self._session.execute(
            insert(voice_segments).values(**asdict(segment)).on_conflict_do_nothing()
        )

    async def get(self, organization: UUID, simulation: UUID, segment: UUID) -> VoiceSegment | None:
        row = (
            (
                await self._session.execute(
                    select(voice_segments).where(
                        voice_segments.c.organization_id == organization,
                        voice_segments.c.simulation_id == simulation,
                        voice_segments.c.id == segment,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return VoiceSegment(**cast(dict[str, Any], dict(row))) if row is not None else None

    async def attach(
        self, organization: UUID, simulation: UUID, segment: UUID, command: UUID
    ) -> None:
        result = await self._session.execute(
            update(voice_segments)
            .where(
                voice_segments.c.organization_id == organization,
                voice_segments.c.simulation_id == simulation,
                voice_segments.c.id == segment,
                voice_segments.c.speaker == "SDR",
                voice_segments.c.command_id.is_(None),
            )
            .values(command_id=command)
            .returning(voice_segments.c.id)
        )
        if result.scalar_one_or_none() is None:
            current = await self.get(organization, simulation, segment)
            if current is None or current.command_id != command:
                raise Conflict("La grabación ya pertenece a otro turno.")
