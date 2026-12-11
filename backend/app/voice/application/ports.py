"""Small contracts for speech, authorized call access and metadata persistence."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.simulations.application.service import (
    ConfirmedVoiceContext,
    LiveVoiceHandoff,
    SimulationExperience,
)
from app.simulations.domain.models import Simulation, TurnLease
from app.voice.domain.models import AudioCapture, SynthesizedSpeech, Transcription, VoiceSegment
from app.voice.domain.timings import TurnAudioTiming


class SpeechToTextPort(Protocol):
    async def transcribe(self, audio: AudioCapture) -> Transcription: ...


class TextToSpeechPort(Protocol):
    async def synthesize(self, text: str) -> SynthesizedSpeech: ...


class VoiceCallAccess(Protocol):
    async def begin_wait(
        self,
        actor: UUID,
        organization: UUID,
        simulation: UUID,
        revision: int,
        now: datetime,
        seconds: float,
    ) -> TurnLease: ...
    async def begin_live_wait(
        self,
        actor: UUID,
        organization: UUID,
        simulation: UUID,
        revision: int,
        now: datetime,
        seconds: float,
    ) -> tuple[Simulation, TurnLease | None]: ...
    async def finish_live_wait(
        self,
        actor: UUID,
        lease: TurnLease,
        now: datetime,
        confirmed: ConfirmedVoiceContext | None,
    ) -> LiveVoiceHandoff: ...
    async def end_wait(self, actor: UUID, lease: TurnLease, now: datetime) -> None: ...
    async def live_state(
        self,
        actor: UUID,
        organization: UUID,
        simulation: UUID,
        *,
        expire_at: datetime | None = None,
    ) -> Simulation: ...
    async def experience(
        self, actor: UUID, organization: UUID, simulation: UUID, *, require_input: bool
    ) -> SimulationExperience: ...


class VoiceRepository(Protocol):
    async def timings(
        self, organization: UUID, simulation: UUID, turns: tuple[UUID, ...]
    ) -> tuple[TurnAudioTiming, ...]: ...
    async def count_captures(self, organization: UUID, simulation: UUID) -> int: ...
    async def add(self, segment: VoiceSegment) -> None: ...
    async def get(
        self, organization: UUID, simulation: UUID, segment: UUID
    ) -> VoiceSegment | None: ...
    async def attach(
        self, organization: UUID, simulation: UUID, segment: UUID, command: UUID
    ) -> None: ...
