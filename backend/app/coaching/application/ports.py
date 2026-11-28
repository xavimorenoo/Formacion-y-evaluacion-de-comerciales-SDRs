"""Small persistence contract for coaching commands and authorized snapshots."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.coaching.domain.engine import CoachingChange
from app.coaching.domain.models import CoachCommand, CoachIntervention
from app.simulations.domain.models import SimulationSnapshot


class CoachingRepository(Protocol):
    async def get_coach_command(
        self,
        organization_id: UUID,
        simulation_id: UUID,
        command_id: UUID,
    ) -> CoachCommand | None: ...
    async def get_intervention(
        self,
        organization_id: UUID,
        simulation_id: UUID,
        intervention_id: UUID,
    ) -> CoachIntervention | None: ...
    async def get_snapshot(
        self,
        organization_id: UUID,
        simulation_id: UUID,
        snapshot_id: UUID,
    ) -> SimulationSnapshot | None: ...
    async def save_coaching(
        self,
        change: CoachingChange,
        expected_revision: int,
        now: datetime,
    ) -> None: ...
