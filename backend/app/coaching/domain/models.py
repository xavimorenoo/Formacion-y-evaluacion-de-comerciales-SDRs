"""Typed coaching decisions; no simulation internals in participant explanations."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.shared.errors import InvalidInput

COACH_RULES_VERSION = 1


class CoachMode(StrEnum):
    ON = "ON"
    OFF = "OFF"


class CoachAction(StrEnum):
    CONTINUE = "CONTINUE"
    REWIND = "REWIND"
    MODE = "MODE"


class CoachResolution(StrEnum):
    CONTINUE = "CONTINUE"
    REWIND = "REWIND"
    MODE_OFF = "MODE_OFF"


class CoachTrigger(StrEnum):
    PREMATURE_PITCH = "PREMATURE_PITCH"
    PREMATURE_MEETING = "PREMATURE_MEETING"
    CLOSED_STREAK = "CLOSED_STREAK"
    NO_QUESTIONS = "NO_QUESTIONS"
    MONOLOGUE = "MONOLOGUE"
    INTEREST_DROP = "INTEREST_DROP"
    UNSUPPORTED_CLAIM = "UNSUPPORTED_CLAIM"
    MISATTRIBUTED_PAIN = "MISATTRIBUTED_PAIN"


@dataclass(frozen=True, slots=True)
class CoachIntervention:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    branch_id: UUID
    turn_id: UUID
    snapshot_id: UUID
    trigger: CoachTrigger
    explanation: str
    recommendation: str
    quote: str
    created_at: datetime
    resolved_at: datetime | None = None
    resolution: CoachResolution | None = None
    rules_version: int = COACH_RULES_VERSION

    def __post_init__(self) -> None:
        if self.created_at.tzinfo is None or self.rules_version != COACH_RULES_VERSION:
            raise InvalidInput("La intervención de coach no es válida.")
        if (self.resolved_at is None) != (self.resolution is None):
            raise InvalidInput("La intervención necesita una resolución y su fecha.")
        if not self.explanation or not self.recommendation or len(self.quote) > 400:
            raise InvalidInput("La explicación del coach no es válida.")


@dataclass(frozen=True, slots=True)
class CoachCommand:
    id: UUID
    input_hash: str
    revision: int
    branch_id: UUID
    action: CoachAction
