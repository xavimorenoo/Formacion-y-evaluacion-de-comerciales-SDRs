from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.shared.errors import InvalidInput


class ResponseStyle(StrEnum):
    CONCISE = "CONCISE"
    CONVERSATIONAL = "CONVERSATIONAL"
    ANALYTICAL = "ANALYTICAL"
    DIRECT = "DIRECT"


def _text(value: str, label: str, maximum: int) -> None:
    if value != value.strip() or not value or len(value) > maximum:
        raise InvalidInput(
            f"{label} debe estar informado y tener como máximo {maximum} caracteres."
        )


def _score(value: int, label: str) -> None:
    if not 0 <= value <= 100:
        raise InvalidInput(f"{label} debe estar entre 0 y 100.")


def _aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidInput(f"{label} debe incluir zona horaria.")


@dataclass(frozen=True, slots=True)
class PersonaProfile:
    name: str
    personality: str
    response_style: ResponseStyle
    initial_patience: int
    skepticism: int
    verbosity: int
    pitch_sensitivity: int
    interruption_tolerance: int
    technical_level: int
    economic_focus: int
    resistance: int

    def __post_init__(self) -> None:
        _text(self.name, "El nombre de la persona", 120)
        _text(self.personality, "La personalidad", 1000)
        for value, label in (
            (self.initial_patience, "La paciencia inicial"),
            (self.skepticism, "El escepticismo"),
            (self.verbosity, "La verbosidad"),
            (self.pitch_sensitivity, "La sensibilidad al pitch"),
            (self.interruption_tolerance, "La tolerancia a interrupciones"),
            (self.technical_level, "El nivel técnico"),
            (self.economic_focus, "La orientación económica"),
            (self.resistance, "La resistencia"),
        ):
            _score(value, label)


@dataclass(frozen=True, slots=True)
class ProspectPersona:
    id: UUID
    organization_id: UUID
    profile: PersonaProfile
    created_by: UUID
    created_at: datetime
    archived_at: datetime | None = None

    def __post_init__(self) -> None:
        _aware(self.created_at, "La fecha de creación")
        if self.archived_at is not None:
            _aware(self.archived_at, "La fecha de archivo")

    def archive(self, at: datetime) -> "ProspectPersona":
        _aware(at, "La fecha de archivo")
        return replace(self, archived_at=at)
