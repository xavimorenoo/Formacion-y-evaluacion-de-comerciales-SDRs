"""Inspect bounded PCM WAV output without depending on a media decoder."""

import io
import wave

from app.shared.errors import InvalidInput
from app.voice.domain.models import MAX_SPEECH_BYTES


def wav_duration(content: bytes, *, require_mono_16k: bool = False) -> int:
    if not 44 <= len(content) <= MAX_SPEECH_BYTES:
        raise InvalidInput("El audio generado supera los límites.")
    try:
        with wave.open(io.BytesIO(content), "rb") as audio:
            frames = audio.getnframes()
            if require_mono_16k and (
                audio.getframerate(),
                audio.getnchannels(),
                audio.getsampwidth(),
            ) != (16_000, 1, 2):
                raise InvalidInput("La grabación no es PCM de 16 kHz en mono.")
            if (
                not 8000 <= audio.getframerate() <= 48000
                or audio.getnchannels() not in {1, 2}
                or audio.getsampwidth() not in {1, 2, 3, 4}
                or frames < 1
                or len(audio.readframes(frames))
                != frames * audio.getnchannels() * audio.getsampwidth()
            ):
                raise InvalidInput("El audio generado no es PCM WAV completo.")
            return max(1, round(frames * 1000 / audio.getframerate()))
    except (wave.Error, EOFError) as error:
        raise InvalidInput("El audio generado no es PCM WAV compatible.") from error
