from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.learning.domain.models import (
    GreatMoment,
    LearningFilters,
    LearningOptions,
    MomentPage,
    MomentStatus,
    ReplayPage,
    SharedReplay,
)
from app.organizations.domain.models import OrganizationContext
from app.simulations.domain.models import SimulationReplay


class LearningSource(Protocol):
    async def load(
        self, context: OrganizationContext, participant: UUID, own: bool, simulation: UUID
    ) -> SimulationReplay | None: ...


class LearningRepository(Protocol):
    async def get_replay(self, organization: UUID, replay: UUID) -> SharedReplay | None: ...
    async def active_replay(self, organization: UUID, simulation: UUID) -> SharedReplay | None: ...
    async def add_replay(self, replay: SharedReplay) -> None: ...
    async def revoke_replay(self, organization: UUID, replay: UUID, at: datetime) -> None: ...
    async def replays(self, organization: UUID, search: str, page: int) -> ReplayPage: ...
    async def moments(self, organization: UUID, filters: LearningFilters) -> MomentPage: ...
    async def options(self, organization: UUID) -> LearningOptions: ...
    async def get_moment(self, organization: UUID, moment: UUID) -> GreatMoment | None: ...
    async def add_moment(self, moment: GreatMoment) -> None: ...
    async def change_moment(
        self,
        organization: UUID,
        moment: UUID,
        revision: int,
        status: MomentStatus,
        actor: UUID,
        at: datetime,
    ) -> None: ...
