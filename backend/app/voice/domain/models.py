"""Bounded, provider-independent speech values; audio bytes are transient."""

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from app.shared.errors import InvalidInput

MAX_CAPTURE_BYTES = 4 * 1024 * 1024
MAX_SPEECH_BYTES = 10 * 1024 * 1024
MAX_CAPTURE_MS = 30_000
AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/mp4", "audio/wav"}


def audio_type(value: str) -> str:
    mime = value.split(";", 1)[0].strip().lower()
    if mime not in AUDIO_TYPES:
        raise InvalidInput("El formato de grabación no es compatible. Continúa por texto.")
    return mime


@dataclass(frozen=True, slots=True)
class AudioCapture:
    content: bytes
    mime_type: str
    duration_ms: int

    def __post_init__(self) -> None:
        if not 16 <= len(self.content) <= MAX_CAPTURE_BYTES:
            raise InvalidInput("La grabación está vacía o supera el límite de 4 MiB.")
        if type(self.duration_ms) is not int or not 250 <= self.duration_ms <= MAX_CAPTURE_MS:
            raise InvalidInput("Graba entre un cuarto de segundo y treinta segundos.")
        mime = audio_type(self.mime_type)
        valid = {
            "audio/webm": self.content.startswith(b"\x1a\x45\xdf\xa3"),
            "audio/ogg": self.content.startswith(b"OggS"),
            "audio/mp4": self.content[4:8] == b"ftyp",
            "audio/wav": self.content.startswith(b"RIFF") and self.content[8:12] == b"WAVE",
        }
        if not valid[mime]:
            raise InvalidInput("La grabación no coincide con su formato declarado.")


@dataclass(frozen=True, slots=True)
class Transcription:
    text: str
    provider: str
    model: str
    duration_ms: int | None = None
    confidence: float | None = None

    def __post_init__(self) -> None:
        if not 1 <= len(self.text.strip()) <= 2000 or not self.provider or not self.model:
            raise InvalidInput("La transcripción no es válida. Puedes continuar por texto.")
        if self.duration_ms is not None and (
            type(self.duration_ms) is not int or not 1 <= self.duration_ms <= MAX_CAPTURE_MS + 1000
        ):
            raise InvalidInput("La duración del proveedor no es válida.")
        if self.confidence is not None and (
            not math.isfinite(self.confidence) or not 0 <= self.confidence <= 1
        ):
            raise InvalidInput("La confianza del proveedor no es válida.")


@dataclass(frozen=True, slots=True)
class SynthesizedSpeech:
    content: bytes
    provider: str
    model: str
    duration_ms: int
    mime_type: str = "audio/wav"

    def __post_init__(self) -> None:
        if (
            not 44 <= len(self.content) <= MAX_SPEECH_BYTES
            or self.mime_type != "audio/wav"
            or not 1 <= self.duration_ms <= 180_000
            or not self.provider
            or not self.model
        ):
            raise InvalidInput("El audio del prospecto no es válido.")


@dataclass(frozen=True, slots=True)
class VoiceSegment:
    id: UUID
    organization_id: UUID
    simulation_id: UUID
    branch_id: UUID
    speaker: Literal["SDR", "PROSPECT"]
    text: str
    provider: str
    model: str
    mime_type: str
    byte_count: int
    duration_ms: int
    provider_duration_ms: int | None
    confidence: float | None
    latency_ms: int
    created_at: datetime
    base_revision: int
    command_id: UUID | None = None
    turn_id: UUID | None = None

    # Capture duration is a browser estimate. Provider duration is kept separately;
    # confidence is absent when the provider does not supply a probability.
