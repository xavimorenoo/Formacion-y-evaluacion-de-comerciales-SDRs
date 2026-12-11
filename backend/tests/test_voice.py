import asyncio
import io
import json
import wave
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest

from app.bootstrap.settings import Settings
from app.organizations.application.ports import OrganizationRepository
from app.shared.errors import AccessDenied, Conflict, DependencyUnavailable, InvalidInput
from app.simulations.application.service import (
    ConfirmedVoiceContext,
    LiveVoiceHandoff,
    SimulationExperience,
)
from app.simulations.domain.models import Simulation, SimulationStart, SimulationStatus, TurnLease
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
    ("sample_rate", "enabled", "uses_pcm"),
    [(16_000, True, True), (24_000, True, False), (16_000, False, False)],
)
async def test_whisper_pcm_route_uses_the_wav_duration(
    sample_rate: int, enabled: bool, uses_pcm: bool
) -> None:
    waveform = io.BytesIO()
    with wave.open(waveform, "wb") as target:
        target.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        target.writeframes(b"\x00\x00" * (sample_rate * 6))

    def respond(request: httpx.Request) -> httpx.Response:
        expected = "/v1/audio/transcriptions" + ("/pcm" if uses_pcm else "")
        assert request.url.path == expected
        assert (b'name="audio_ctx"\r\n\r\n384\r\n' in request.content) is uses_pcm
        assert b'name="no_timestamps"' not in request.content
        assert (b'name="token_timestamps"\r\n\r\nfalse\r\n' in request.content) is uses_pcm
        assert (b'name="no_language_probabilities"\r\n\r\ntrue\r\n' in request.content) is uses_pcm
        return httpx.Response(200, json={"text": "¿Cómo gestionan sus pedidos?"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        adapter = CompatibleSpeechToTextAdapter(
            CompatibleSpeechTransport(client, "https://speech.test/v1", "whisper-base"),
            whisper_pcm_fast_path=enabled,
        )
        # A browser estimate may differ from the actual WAV length.
        await adapter.transcribe(AudioCapture(waveform.getvalue(), "audio/wav", 1000))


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
    organization_locked = False

    class Calls:
        revoked = False
        changed = False
        live_checks: list[bool]

        def __init__(self) -> None:
            self.live_checks = []
            self.experience_checks: list[tuple[bool, bool]] = []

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

        async def begin_live_wait(
            self,
            actor: UUID,
            organization: UUID,
            simulation: UUID,
            revision: int,
            now: datetime,
            seconds: float,
        ) -> tuple[Simulation, TurnLease | None]:
            return await fixture.runner.begin_live_voice_wait(
                actor, organization, simulation, revision, now, seconds
            )

        async def finish_live_wait(
            self,
            actor: UUID,
            lease: TurnLease,
            now: datetime,
            confirmed: ConfirmedVoiceContext | None,
        ) -> LiveVoiceHandoff:
            self.live_checks.append(True)
            if self.revoked:
                raise AccessDenied("Acceso revocado.")
            handoff = await fixture.runner.finish_live_voice_wait(actor, lease, now, confirmed)
            if self.changed:
                return replace(handoff, simulation=replace(handoff.simulation, revision=2))
            return handoff

        async def live_state(
            self,
            actor: UUID,
            organization: UUID,
            simulation: UUID,
            *,
            expire_at: datetime | None = None,
        ) -> Simulation:
            self.live_checks.append(expire_at is not None)
            if self.revoked:
                raise AccessDenied("Acceso revocado.")
            state = await fixture.runner.live_voice_state(
                actor, organization, simulation, expire_at=expire_at
            )
            return replace(state, revision=2) if self.changed else state

        async def experience(self, *args: object, require_input: bool) -> SimulationExperience:
            self.experience_checks.append((require_input, organization_locked))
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
            nonlocal organization_locked
            organization_locked = True

    calls = Calls()

    @asynccontextmanager
    async def transaction() -> AsyncIterator[VoiceSession]:
        nonlocal organization_locked
        fixture.in_transaction = True
        fixture.transactions += 1
        previous, lease = fixture.simulations.current, fixture.simulations.lease
        saved = list(segments.items)
        try:
            yield VoiceSession(
                fixture.actor,
                cast(VoiceCallAccess, calls),
                cast(VoiceRepository, segments),
                cast(OrganizationRepository, Organizations()),
            )
        except BaseException:
            fixture.simulations.current, fixture.simulations.lease = previous, lease
            segments.items[:] = saved
            raise
        finally:
            fixture.in_transaction = False
            organization_locked = False

    return fixture, start, calls, segments, transaction


async def test_transcription_runs_outside_sql_and_does_not_advance_the_engine() -> None:
    fixture, start, calls, segments, transaction = await voice_fixture()

    class Provider:
        async def transcribe(self, audio: AudioCapture) -> Transcription:
            assert not fixture.in_transaction
            return Transcription("¿Cómo gestionáis este proceso?", "test", "test-model", 950, 0.8)

    segment = await VoiceWorkflow(Provider(), FakeTextToSpeechAdapter()).transcribe(
        transaction, fixture.tenant, start.simulation.id, 1, await clip(), lambda: NOW
    )
    assert segment.confidence == 0.8 and segment.provider_duration_ms == 950
    assert segment.command_id is None and len(segments.items) == 1
    assert calls.experience_checks == [(True, False), (False, False), (True, True)]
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
@pytest.mark.parametrize("continuous_voice", [False, True])
async def test_reauthorization_revision_and_timeout_prevent_transcription_write(
    failure: str,
    continuous_voice: bool,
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
        workflow = VoiceWorkflow(Provider(), FakeTextToSpeechAdapter(), timeout_seconds=0.01)
        if continuous_voice:
            await workflow.capture_live(
                transaction,
                fixture.tenant,
                start.simulation.id,
                1,
                await clip(),
                lambda: NOW,
                _unexpected_prepare,
            )
        else:
            await workflow.transcribe(
                transaction, fixture.tenant, start.simulation.id, 1, await clip(), lambda: NOW
            )
    assert segments.items == []


@pytest.mark.parametrize("change_branch", [False, True])
async def test_live_capture_rechecks_branch_without_loading_history(
    monkeypatch: pytest.MonkeyPatch, change_branch: bool
) -> None:
    fixture, start, calls, segments, transaction = await voice_fixture()

    async def forbidden_replay(*args: object) -> None:
        pytest.fail("The live capture loaded a replay")

    monkeypatch.setattr(fixture.simulations, "replay", forbidden_replay)

    class Provider:
        async def transcribe(self, audio: AudioCapture) -> Transcription:
            assert not fixture.in_transaction and fixture.simulations.lease is not None
            if change_branch:
                assert fixture.simulations.current is not None
                fixture.simulations.current = replace(
                    fixture.simulations.current, active_branch_id=uuid4()
                )
            return Transcription("¿Qué problema queréis resolver?", "test", "model")

    workflow = VoiceWorkflow(Provider(), FakeTextToSpeechAdapter())
    audio = await clip()
    if change_branch:
        with pytest.raises(Conflict, match="ha cambiado de rama"):
            await workflow.capture_live(
                transaction,
                fixture.tenant,
                start.simulation.id,
                1,
                audio,
                lambda: NOW,
                _unexpected_prepare,
            )
        assert not segments.items
    else:

        async def prepare(
            session: VoiceSession, capture: VoiceSegment, handoff: LiveVoiceHandoff
        ) -> UUID:
            assert fixture.in_transaction and fixture.transactions == 2
            assert fixture.simulations.lease is None and segments.items == [capture]
            assert handoff.simulation.active_branch_id == capture.branch_id
            return capture.id

        segment, pending = await workflow.capture_live(
            transaction,
            fixture.tenant,
            start.simulation.id,
            1,
            audio,
            lambda: NOW,
            prepare,
        )
        assert segment.branch_id == start.branch.id
        assert pending == segment.id and len(segments.items) == 1
    assert calls.live_checks == [True]
    assert fixture.transactions == (3 if change_branch else 2)
    assert fixture.simulations.lease is None


async def test_expired_live_call_is_closed_before_transcribing() -> None:
    fixture, start, _, segments, transaction = await voice_fixture()
    limit = fixture.sealed.difficulty.time_limit_seconds
    assert limit is not None

    class Provider:
        async def transcribe(self, audio: AudioCapture) -> Transcription:
            pytest.fail("The expired call reached the speech provider")

    with pytest.raises(Conflict, match="práctica ya no está activa"):
        await VoiceWorkflow(Provider(), FakeTextToSpeechAdapter()).capture_live(
            transaction,
            fixture.tenant,
            start.simulation.id,
            1,
            await clip(),
            lambda: NOW + timedelta(seconds=limit),
            _unexpected_prepare,
        )
    assert fixture.simulations.current is not None
    assert fixture.simulations.current.status is SimulationStatus.ENDED
    assert fixture.simulations.current.revision == 2
    assert not segments.items and fixture.simulations.lease is None


async def _unexpected_prepare(
    session: VoiceSession, capture: VoiceSegment, handoff: LiveVoiceHandoff
) -> None:
    pytest.fail("A failed live capture must never reserve a turn")


async def test_live_turn_reservation_failure_rolls_back_capture_and_releases_pause() -> None:
    fixture, start, _, segments, transaction = await voice_fixture()

    async def fail_preparation(
        session: VoiceSession, captured: VoiceSegment, handoff: LiveVoiceHandoff
    ) -> None:
        assert fixture.in_transaction and segments.items == [captured]
        assert fixture.simulations.lease is None
        raise Conflict("Turno ya procesado.")

    with pytest.raises(Conflict, match="Turno ya procesado"):
        await VoiceWorkflow(FakeSpeechToTextAdapter(), FakeTextToSpeechAdapter()).capture_live(
            transaction,
            fixture.tenant,
            start.simulation.id,
            1,
            await clip(),
            lambda: NOW,
            fail_preparation,
        )
    assert segments.items == [] and fixture.simulations.lease is None
    assert fixture.transactions == 3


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
