import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import UUID

import httpx
import pytest

from app.bootstrap.settings import Settings
from app.organizations.application.ports import OrganizationRepository
from app.shared.errors import AccessDenied, Conflict, DependencyUnavailable, InvalidInput
from app.simulations.application.service import SimulationExperience
from app.simulations.domain.models import SimulationStart, TurnLease
from app.voice.application.ports import VoiceCallAccess, VoiceRepository
from app.voice.application.workflow import VoiceSession, VoiceWorkflow
from app.voice.domain.models import AudioCapture, Transcription, VoiceSegment, audio_type
from app.voice.infrastructure.audio import wav_duration
from app.voice.infrastructure.compatible import (
    CompatibleSpeechToTextAdapter,
    CompatibleSpeechTransport,
    CompatibleTextToSpeechAdapter,
)
from app.voice.infrastructure.fake import FakeSpeechToTextAdapter, FakeTextToSpeechAdapter
from tests.test_scenario_domain import NOW
from tests.test_simulation_turn_workflow import Fixture


async def clip() -> AudioCapture:
    tone = await FakeTextToSpeechAdapter().synthesize("Ejemplo")
    return AudioCapture(tone.content, "audio/wav", 1000)


@pytest.mark.parametrize("mime", ["audio/webm;codecs=opus", "audio/ogg", "audio/mp4", "audio/wav"])
def test_recorder_formats_are_normalized(mime: str) -> None:
    assert audio_type(mime) == mime.split(";")[0]


@pytest.mark.parametrize(
    "mime,duration,content",
    [
        ("text/html", 1000, b"bad container bytes"),
        ("audio/wav", 1000, b"bad container bytes"),
        ("audio/webm", True, b"\x1a\x45\xdf\xa3" + b"0" * 20),
        ("audio/webm", 30_001, b"\x1a\x45\xdf\xa3" + b"0" * 20),
        ("audio/webm", 1000, b"\x1a\x45\xdf\xa3" + b"0" * (4 * 1024 * 1024)),
    ],
    ids=["unsupported", "wrong-header", "boolean-duration", "too-long", "too-large"],
)
def test_audio_bounds_and_container_claims_fail_closed(
    mime: str, duration: int, content: bytes
) -> None:
    with pytest.raises(InvalidInput):
        AudioCapture(content, mime, duration)


async def test_fake_is_explicit_does_not_claim_confidence_or_actual_recognition() -> None:
    audio = await clip()
    result = await FakeSpeechToTextAdapter().transcribe(audio)
    assert result.provider == "fake" and result.duration_ms is result.confidence is None
    assert "gestionáis" in result.text
    speech = await FakeTextToSpeechAdapter().synthesize(result.text)
    assert speech.model == "demo-tone" and wav_duration(speech.content) == 250


async def test_compatible_adapters_use_separate_contracts_with_bounded_audio_and_no_prompt() -> (
    None
):
    tone = await FakeTextToSpeechAdapter().synthesize("Ejemplo")
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("transcriptions"):
            assert b"verbose_json" in request.content and b"capture.wav" in request.content
            assert b"prompt" not in request.content
            return httpx.Response(
                200, json={"text": "¿Cómo gestionáis este proceso?", "duration": 1.0}
            )
        assert json.loads(request.content) == {
            "model": "test-model",
            "input": "Respuesta confirmada.",
            "voice": "test-voice",
            "response_format": "wav",
        }
        return httpx.Response(200, content=tone.content)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        transport = CompatibleSpeechTransport(client, "https://speech.test/v1", "test-model")
        result = await CompatibleSpeechToTextAdapter(transport).transcribe(await clip())
        assert result.duration_ms == 1000 and result.confidence is None
        speech = await CompatibleTextToSpeechAdapter(transport, "test-voice").synthesize(
            "Respuesta confirmada."
        )
        assert speech.duration_ms == 250 and len(requests) == 2


@pytest.mark.parametrize(
    "body",
    [
        b'{"text":"uno","text":"dos"}',
        b'{"text":"hola","duration":NaN}',
        b'{"text":true}',
        b'{"text":""}',
        b'{"text":"hola","duration":true}',
        b'{"text":"hola","confidence":true}',
        b'{"text":"hola","confidence":1.5}',
    ],
)
async def test_provider_invalid_transcript_is_safe_and_never_invents_confidence(
    body: bytes,
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body))
    ) as client:
        adapter = CompatibleSpeechToTextAdapter(
            CompatibleSpeechTransport(client, "https://speech.test", "model")
        )
        with pytest.raises(DependencyUnavailable) as error:
            await adapter.transcribe(await clip())
        assert "hola" not in str(error.value) and "uno" not in str(error.value)


@pytest.mark.parametrize(
    "status,body",
    [
        (503, b"PRIVATE PROVIDER ERROR"),
        (200, b"not a WAV file"),
        (200, b"0" * (10 * 1024 * 1024 + 1)),
    ],
    ids=["unavailable", "invalid-wav", "too-large"],
)
async def test_tts_invalid_or_excessive_output_retains_safe_text_fallback(
    status: int, body: bytes
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(status, content=body))
    ) as client:
        adapter = CompatibleTextToSpeechAdapter(
            CompatibleSpeechTransport(client, "https://speech.test", "model"), "voice"
        )
        with pytest.raises(DependencyUnavailable) as error:
            await adapter.synthesize("Texto confirmado.")
        assert "PRIVATE" not in str(error.value)


class Segments:
    def __init__(self) -> None:
        self.items: list[VoiceSegment] = []

    async def count_captures(self, organization: UUID, simulation: UUID) -> int:
        return len(self.items)

    async def add(self, segment: VoiceSegment) -> None:
        self.items.append(segment)


async def voice_fixture() -> tuple[
    Fixture,
    SimulationStart,
    Any,
    Segments,
    Callable[[], AbstractAsyncContextManager[VoiceSession]],
]:
    fixture = Fixture()
    start = await fixture.runner.start(
        fixture.actor, fixture.tenant, fixture.sealed.id, "Hipótesis", 1, NOW
    )
    current = await fixture.runner.experience(fixture.actor, fixture.tenant, start.simulation.id)
    segments = Segments()

    class Calls:
        revoked = False
        changed = False

        async def begin_wait(
            self,
            actor: UUID,
            organization: UUID,
            simulation: UUID,
            revision: int,
            now: datetime,
            seconds: float,
        ) -> TurnLease:
            return await fixture.runner.begin_external_wait(
                actor, organization, simulation, revision, now, seconds
            )

        async def end_wait(self, actor: UUID, lease: TurnLease, now: datetime) -> None:
            if self.revoked:
                raise AccessDenied("Acceso revocado.")
            await fixture.runner.abandon_turn(actor, lease, now)

        async def experience(self, *args: object, require_input: bool) -> SimulationExperience:
            if self.revoked:
                raise AccessDenied("Acceso revocado.")
            if self.changed:
                return replace(
                    current,
                    replay=replace(
                        current.replay, simulation=replace(current.replay.simulation, revision=2)
                    ),
                )
            return current

    class Organizations:
        async def lock_organization(self, organization: UUID) -> None:
            pass

    calls = Calls()

    @asynccontextmanager
    async def transaction() -> AsyncIterator[VoiceSession]:
        fixture.in_transaction = True
        try:
            yield VoiceSession(
                fixture.actor,
                cast(VoiceCallAccess, calls),
                cast(VoiceRepository, segments),
                cast(OrganizationRepository, Organizations()),
            )
        finally:
            fixture.in_transaction = False

    return fixture, start, calls, segments, transaction


async def test_transcription_runs_outside_sql_and_does_not_advance_the_engine() -> None:
    fixture, start, _, segments, transaction = await voice_fixture()

    class Provider:
        async def transcribe(self, audio: AudioCapture) -> Transcription:
            assert not fixture.in_transaction
            return Transcription("¿Cómo gestionáis este proceso?", "test", "test-model", 950, 0.8)

    segment = await VoiceWorkflow(Provider(), FakeTextToSpeechAdapter()).transcribe(
        transaction, fixture.tenant, start.simulation.id, 1, await clip(), lambda: NOW
    )
    assert segment.confidence == 0.8 and segment.provider_duration_ms == 950
    assert segment.command_id is None and len(segments.items) == 1
    assert fixture.simulations.current is not None and fixture.simulations.current.revision == 1
    assert not fixture.simulations.commands


async def test_speech_latency_uses_a_bounded_clock_pause_without_a_turn() -> None:
    fixture, start, _, _, transaction = await voice_fixture()

    class Provider:
        async def transcribe(self, audio: AudioCapture) -> Transcription:
            assert not fixture.in_transaction and fixture.simulations.lease is not None
            fixture.now += timedelta(seconds=5)
            return Transcription("Texto de prueba para revisar.", "test", "model")

    await VoiceWorkflow(Provider(), FakeTextToSpeechAdapter()).transcribe(
        transaction,
        fixture.tenant,
        start.simulation.id,
        1,
        await clip(),
        lambda: fixture.now,
    )
    assert fixture.simulations.lease is None
    assert fixture.simulations.current is not None
    assert fixture.simulations.current.excluded_seconds == 5
    assert fixture.simulations.current.revision == 1


@pytest.mark.parametrize("failure", ["revoked", "changed", "timeout"])
async def test_reauthorization_revision_and_timeout_prevent_transcription_write(
    failure: str,
) -> None:
    fixture, start, calls, segments, transaction = await voice_fixture()

    class Provider:
        async def transcribe(self, audio: AudioCapture) -> Transcription:
            assert not fixture.in_transaction
            if failure == "revoked":
                calls.revoked = True
            elif failure == "changed":
                calls.changed = True
            else:
                await asyncio.sleep(0.05)
            return Transcription("Texto de prueba para revisar.", "test", "model")

    with pytest.raises((AccessDenied, Conflict, DependencyUnavailable)):
        await VoiceWorkflow(Provider(), FakeTextToSpeechAdapter(), timeout_seconds=0.01).transcribe(
            transaction, fixture.tenant, start.simulation.id, 1, await clip(), lambda: NOW
        )
    assert segments.items == []


@pytest.mark.parametrize(
    "options",
    [
        {"stt_provider": "compatible"},
        {"tts_provider": "compatible"},
        {"stt_base_url": "http://untrusted.test/v1"},
        {"tts_base_url": "https://user:password@speech.test/v1"},
    ],
)
def test_voice_configuration_requires_explicit_safe_endpoint(options: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, **options)
