"""Temporary assessment batteries, independent of authentication and persistence."""

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from app.scenarios.domain.models import PublicBrief
from app.shared.errors import AccessDenied, InvalidInput


class ResultsPolicy(StrEnum):
    WITHHELD = "WITHHELD"
    AFTER_COMPLETION = "AFTER_COMPLETION"


@dataclass(frozen=True, slots=True)
class Assessment:
    id: UUID
    organization_id: UUID
    candidate_name: str
    email: str
    token_hash: str
    created_at: datetime
    expires_at: datetime
    results_policy: ResultsPolicy
    participant_membership_id: UUID | None = None
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None

    def require_available(self, now: datetime) -> None:
        if self.revoked_at is not None or now >= self.expires_at:
            raise AccessDenied("La invitación ha caducado o ha sido revocada.")


@dataclass(frozen=True, slots=True)
class AssessmentSlot:
    id: UUID
    assessment_id: UUID
    scenario_version_id: UUID
    position: int
    simulation_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class SlotView:
    id: UUID
    scenario_version_id: UUID
    scenario_title: str
    version_number: int
    position: int
    simulation_id: UUID | None
    status: str
    public_brief: PublicBrief
    available: bool


@dataclass(frozen=True, slots=True)
class AssessmentView:
    id: UUID
    organization_id: UUID
    candidate_name: str
    email: str
    expires_at: datetime
    results_policy: ResultsPolicy
    status: str
    accepted_at: datetime | None
    slots: tuple[SlotView, ...]


@dataclass(frozen=True, slots=True)
class InvitationCreated:
    assessment: AssessmentView
    token: str


def invitation_hash(token: str) -> str:
    if not 40 <= len(token) <= 100 or re.fullmatch(r"[A-Za-z0-9_-]+", token) is None:
        raise InvalidInput("El enlace de invitación no es válido.")
    return hashlib.sha256(token.encode()).hexdigest()


def validate_invitation(
    name: str, email: str, versions: tuple[UUID, ...], expires: datetime, now: datetime
) -> tuple[str, str]:
    name, email = name.strip(), email.strip().lower()
    if (
        not 1 <= len(name) <= 100
        or len(email) > 254
        or re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) is None
    ):
        raise InvalidInput("Indica un nombre y un correo válidos.")
    if len(versions) not in (2, 3) or len(set(versions)) != len(versions):
        raise InvalidInput("Selecciona dos o tres versiones distintas.")
    if expires.tzinfo is None or not now < expires <= now + timedelta(days=30):
        raise InvalidInput("La caducidad debe ser futura y no superar 30 días.")
    return name, email
