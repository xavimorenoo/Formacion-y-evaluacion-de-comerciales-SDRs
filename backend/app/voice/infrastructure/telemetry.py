"""Observe existing speech ports without changing their audio/text contracts."""

import asyncio
from time import perf_counter

from app.shared.telemetry.ai import AIEvent, AIObserver, notify, references
from app.voice.application.ports import SpeechToTextPort, TextToSpeechPort
from app.voice.domain.models import AudioCapture, SynthesizedSpeech, Transcription


class ObservedSpeechToText:
    def __init__(
        self, provider: SpeechToTextPort, observer: AIObserver, mode: str, model: str
    ) -> None:
        self._provider, self._observer, self._mode, self._model = provider, observer, mode, model

    async def transcribe(self, audio: AudioCapture) -> Transcription:
        started, status = perf_counter(), "success"
        provider, model = self._mode, self._model
        try:
            result = await self._provider.transcribe(audio)
            provider, model = result.provider, result.model
            return result
        except asyncio.CancelledError:
            status = "cancelled"
            raise
        except Exception:
            status = "unavailable"
            raise
        finally:
            notify(
                self._observer,
                AIEvent(
                    operation="speech_to_text",
                    provider=provider,
                    model=model,
                    status=status,
                    latency_ms=int((perf_counter() - started) * 1000),
                    **references(),
                ),
            )


class ObservedTextToSpeech:
    def __init__(
        self, provider: TextToSpeechPort, observer: AIObserver, mode: str, model: str
    ) -> None:
        self._provider, self._observer, self._mode, self._model = provider, observer, mode, model

    async def synthesize(self, text: str) -> SynthesizedSpeech:
        started, status = perf_counter(), "success"
        provider, model = self._mode, self._model
        try:
            result = await self._provider.synthesize(text)
            provider, model = result.provider, result.model
            return result
        except asyncio.CancelledError:
            status = "cancelled"
            raise
        except Exception:
            status = "unavailable"
            raise
        finally:
            notify(
                self._observer,
                AIEvent(
                    operation="text_to_speech",
                    provider=provider,
                    model=model,
                    status=status,
                    latency_ms=int((perf_counter() - started) * 1000),
                    **references(),
                ),
            )
