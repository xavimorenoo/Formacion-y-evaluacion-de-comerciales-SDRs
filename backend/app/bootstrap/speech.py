"""Independent STT/TTS selection and HTTP lifetime at the composition root."""

import httpx

from app.bootstrap.settings import Settings
from app.shared.telemetry.ai import AIObserver
from app.voice.application.ports import SpeechToTextPort, TextToSpeechPort
from app.voice.infrastructure.compatible import (
    CompatibleSpeechToTextAdapter,
    CompatibleSpeechTransport,
    CompatibleTextToSpeechAdapter,
)
from app.voice.infrastructure.fake import FakeSpeechToTextAdapter, FakeTextToSpeechAdapter
from app.voice.infrastructure.telemetry import ObservedSpeechToText, ObservedTextToSpeech


class SpeechProviders:
    def __init__(self, settings: Settings, observer: AIObserver | None = None) -> None:
        self._client = httpx.AsyncClient(
            trust_env=False, follow_redirects=False, verify=settings.provider_tls()
        )
        self.stt: SpeechToTextPort = FakeSpeechToTextAdapter()
        self.tts: TextToSpeechPort = FakeTextToSpeechAdapter()
        self.stt_mode, self.tts_mode = settings.stt_provider, settings.tts_provider
        if settings.stt_provider == "compatible":
            assert settings.stt_base_url is not None and settings.stt_model is not None
            self.stt = CompatibleSpeechToTextAdapter(
                CompatibleSpeechTransport(
                    self._client,
                    settings.stt_base_url,
                    settings.stt_model,
                    settings.stt_api_key.get_secret_value() if settings.stt_api_key else None,
                    settings.voice_timeout_seconds,
                    settings.voice_concurrency,
                ),
                whisper_pcm_fast_path=settings.stt_whisper_pcm_fast_path,
            )
        if settings.tts_provider == "compatible":
            assert settings.tts_base_url is not None and settings.tts_model is not None
            self.tts = CompatibleTextToSpeechAdapter(
                CompatibleSpeechTransport(
                    self._client,
                    settings.tts_base_url,
                    settings.tts_model,
                    settings.tts_api_key.get_secret_value() if settings.tts_api_key else None,
                    settings.voice_timeout_seconds,
                    settings.voice_concurrency,
                ),
                settings.tts_voice,
            )

        if observer is not None:
            self.stt = ObservedSpeechToText(
                self.stt, observer, settings.stt_provider, settings.stt_model or "deterministic"
            )
            self.tts = ObservedTextToSpeech(
                self.tts, observer, settings.tts_provider, settings.tts_model or "deterministic"
            )

    async def close(self) -> None:
        await self._client.aclose()
