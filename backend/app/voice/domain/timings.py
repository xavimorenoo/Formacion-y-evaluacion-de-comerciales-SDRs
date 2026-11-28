"""Duration ratios require complete audio coverage of the effective transcript."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TurnAudioTiming:
    turn_id: UUID
    speaker: str
    duration_ms: int
    is_fake: bool


@dataclass(frozen=True, slots=True)
class VoiceStatistics:
    status: Literal["COMPLETE", "PARTIAL", "NONE"]
    covered_turns: int
    expected_turns: int
    sdr_duration_ms: int
    prospect_duration_ms: int
    sdr_percent: float | None
    prospect_percent: float | None
    is_fake: bool
    basis: str = "RECORDED_AUDIO_DURATION"


def voice_statistics(
    expected: tuple[UUID, ...], audio: tuple[TurnAudioTiming, ...]
) -> VoiceStatistics:
    needed = set(expected)
    unique = {item.turn_id: item for item in audio if item.turn_id in needed}
    sdr = sum(item.duration_ms for item in unique.values() if item.speaker == "SDR")
    prospect = sum(item.duration_ms for item in unique.values() if item.speaker == "PROSPECT")
    complete = bool(needed) and len(unique) == len(needed) and sdr + prospect > 0
    return VoiceStatistics(
        "COMPLETE" if complete else "PARTIAL" if unique else "NONE",
        len(unique),
        len(needed),
        sdr,
        prospect,
        round(100 * sdr / (sdr + prospect), 2) if complete else None,
        round(100 * prospect / (sdr + prospect), 2) if complete else None,
        any(item.is_fake for item in unique.values()),
    )
