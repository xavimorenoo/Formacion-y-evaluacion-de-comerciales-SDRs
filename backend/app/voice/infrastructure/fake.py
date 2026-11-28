"""Explicit demo transcription and test tone; neither claims to recognize/speak."""

import io
import math
import struct
import wave

from app.voice.domain.models import AudioCapture, SynthesizedSpeech, Transcription


class FakeSpeechToTextAdapter:
    async def transcribe(self, audio: AudioCapture) -> Transcription:
        return Transcription(
            "Hola, ¿cómo gestionáis actualmente este proceso y qué dificultades encontráis?",
            "fake",
            "demo-transcription",
            None,
            None,
        )


class FakeTextToSpeechAdapter:
    async def synthesize(self, text: str) -> SynthesizedSpeech:
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(
                b"".join(
                    struct.pack("<h", round(1200 * math.sin(2 * math.pi * 440 * index / 16000)))
                    for index in range(4000)
                )
            )
        return SynthesizedSpeech(buffer.getvalue(), "fake", "demo-tone", 250)
