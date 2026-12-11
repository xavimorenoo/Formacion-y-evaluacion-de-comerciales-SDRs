"""HTTP adapters for the configurable transcription/speech API contract."""

import asyncio
import json
import math
from typing import Any

import httpx

from app.shared.errors import DependencyUnavailable, InvalidInput
from app.voice.domain.models import (
    MAX_SPEECH_BYTES,
    AudioCapture,
    SynthesizedSpeech,
    Transcription,
)
from app.voice.infrastructure.audio import wav_duration


class CompatibleSpeechTransport:
    def __init__(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 20,
        concurrency: int = 4,
    ) -> None:
        self.client, self.base_url, self.model = client, base_url.rstrip("/"), model
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.timeout = timeout_seconds
        self.slots = asyncio.Semaphore(concurrency)

    async def request(self, path: str, maximum: int, **payload: Any) -> bytes:
        try:
            async with (
                asyncio.timeout(self.timeout),
                self.slots,
                self.client.stream(
                    "POST",
                    f"{self.base_url}/audio/{path}",
                    headers=self.headers,
                    timeout=self.timeout,
                    **payload,
                ) as response,
            ):
                if response.status_code != 200:
                    raise DependencyUnavailable(
                        "El proveedor de voz no está disponible. Continúa por texto."
                    )
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > maximum:
                        raise DependencyUnavailable(
                            "La respuesta de voz supera los límites. Continúa por texto."
                        )
                return bytes(content)
        except (httpx.HTTPError, TimeoutError) as error:
            raise DependencyUnavailable(
                "El proveedor de voz no respondió a tiempo. Continúa por texto."
            ) from error


class CompatibleSpeechToTextAdapter:
    def __init__(
        self, transport: CompatibleSpeechTransport, *, whisper_pcm_fast_path: bool = False
    ) -> None:
        self._transport = transport
        self._whisper_pcm_fast_path = whisper_pcm_fast_path

    async def transcribe(self, audio: AudioCapture) -> Transcription:
        extension = {
            "audio/webm": "webm",
            "audio/ogg": "ogg",
            "audio/mp4": "mp4",
            "audio/wav": "wav",
        }[audio.mime_type]
        data = {
            "model": self._transport.model,
            "language": "es",
            "response_format": "verbose_json",
        }
        path = "transcriptions"
        if self._whisper_pcm_fast_path and audio.mime_type == "audio/wav":
            try:
                duration = wav_duration(audio.content, require_mono_16k=True)
            except InvalidInput:
                pass  # The conversion endpoint still handles other WAV variants.
            else:
                path = "transcriptions/pcm"
                # Whisper's encoder uses 20 ms frames. Keep padding around the speech.
                frames = (duration + 1280 + 19) // 20
                data["audio_ctx"] = str(max(224, min(1500, ((frames + 31) // 32) * 32)))
                # Keep segment timestamps to prevent looping decodes on short utterances.
                data["token_timestamps"] = "false"
                # The pilot fixes the language and does not use language scores.
                data["no_language_probabilities"] = "true"
        raw = await self._transport.request(
            path,
            256 * 1024,
            files={"file": (f"capture.{extension}", audio.content, audio.mime_type)},
            data=data,
        )
        try:
            value = json.loads(raw, parse_constant=_reject_constant, object_pairs_hook=_unique_keys)
            if not isinstance(value, dict) or not isinstance(value.get("text"), str):
                raise ValueError("missing text")
            seconds = value.get("duration")
            if seconds is not None and (
                type(seconds) not in {int, float} or not math.isfinite(seconds) or seconds <= 0
            ):
                raise ValueError("invalid duration")
            confidence = value.get("confidence")
            if confidence is not None and type(confidence) not in {int, float}:
                raise ValueError("invalid confidence")
            return Transcription(
                value["text"].strip(),
                "compatible",
                self._transport.model,
                round(seconds * 1000) if seconds is not None else None,
                confidence,
            )
        except (ValueError, TypeError, InvalidInput) as error:
            raise DependencyUnavailable(
                "La transcripción del proveedor no es válida. Continúa por texto."
            ) from error


class CompatibleTextToSpeechAdapter:
    def __init__(self, transport: CompatibleSpeechTransport, voice: str) -> None:
        self._transport, self._voice = transport, voice

    async def synthesize(self, text: str) -> SynthesizedSpeech:
        content = await self._transport.request(
            "speech",
            MAX_SPEECH_BYTES,
            json={
                "model": self._transport.model,
                "input": text,
                "voice": self._voice,
                "response_format": "wav",
            },
        )
        try:
            return SynthesizedSpeech(
                content, "compatible", self._transport.model, wav_duration(content)
            )
        except InvalidInput as error:
            raise DependencyUnavailable(
                "El proveedor devolvió audio incompatible. Continúa por texto."
            ) from error


def _reject_constant(value: str) -> None:
    raise ValueError("nonfinite JSON")


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result
