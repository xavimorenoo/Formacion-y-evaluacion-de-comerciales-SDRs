"""Curated organizational learning refers to a frozen, effective call history."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.evaluations.domain.report import PostCallReport
from app.scenarios.domain.models import SpinLayer
from app.shared.errors import InvalidInput


class MomentStatus(StrEnum):
    PROPOSED = "PROPOSED"
    PUBLISHED = "PUBLISHED"
    WITHDRAWN = "WITHDRAWN"


def text(value: str, maximum: int) -> None:
    if not value or value != value.strip() or len(value) > maximum:
        raise InvalidInput(f"Indica un texto sin espacios exteriores de 1 a {maximum} caracteres.")


@dataclass(frozen=True, slots=True)
class MomentDraft:
    title: str
    explanation: str
    spin: SpinLayer | None = None
    objection: str | None = None

    def __post_init__(self) -> None:
        text(self.title, 160)
        text(self.explanation, 1000)
        if self.objection is not None:
            text(self.objection, 80)


@dataclass(frozen=True, slots=True)
class ReplaySummary:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    branch_id: UUID
    final_revision: int
    participant_membership_id: UUID
    title: str
    participant_name: str
    industry: str
    persona: str
    product: str
    published_by: UUID
    published_at: datetime
    revoked_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class TurnReference:
    id: UUID
    branch_id: UUID


@dataclass(frozen=True, slots=True)
class SharedReplay:
    summary: ReplaySummary
    report: PostCallReport
    turns: tuple[TurnReference, ...]
    objections: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GreatMoment:
    id: UUID
    organization_id: UUID
    replay_id: UUID
    simulation_id: UUID
    turn_branch_id: UUID
    turn_id: UUID
    quote: str
    draft: MomentDraft
    industry: str
    persona: str
    product: str
    status: MomentStatus
    revision: int
    created_by: UUID
    created_at: datetime
    confirmed_by: UUID | None = None
    confirmed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class LearningFilters:
    search: str = ""
    spin: SpinLayer | None = None
    objection: str | None = None
    industry: str | None = None
    persona: str | None = None
    product: str | None = None
    status: MomentStatus = MomentStatus.PUBLISHED
    page: int = 1

    def __post_init__(self) -> None:
        if not 1 <= self.page <= 10000 or len(self.search) > 120:
            raise InvalidInput("Los filtros no son válidos.")
        for value in (self.objection, self.industry, self.persona, self.product):
            if value is not None:
                text(value, 500)


@dataclass(frozen=True, slots=True)
class ReplayPage:
    items: tuple[ReplaySummary, ...]
    total: int
    page: int
    page_size: int = 12


@dataclass(frozen=True, slots=True)
class MomentPage:
    items: tuple[GreatMoment, ...]
    total: int
    page: int
    page_size: int = 12


@dataclass(frozen=True, slots=True)
class LearningOptions:
    industries: tuple[str, ...]
    personas: tuple[str, ...]
    products: tuple[str, ...]
    objections: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LearningCapabilities:
    can_publish: bool
    can_propose: bool
    options: LearningOptions


@dataclass(frozen=True, slots=True)
class ReplayDetail:
    replay: ReplaySummary
    report: PostCallReport
    objections: tuple[str, ...]
    can_publish: bool
    can_propose: bool
