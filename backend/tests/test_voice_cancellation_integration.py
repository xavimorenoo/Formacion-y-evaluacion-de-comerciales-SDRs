import asyncio

import pytest

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.voice.domain.models import AudioCapture, Transcription
from app.voice.infrastructure.fake import FakeSpeechToTextAdapter, FakeTextToSpeechAdapter
from tests.asgi_socket import websocket
from tests.local_identity import LocalIdentity, local_sql
from tests.test_scenario_integration import identity as identity
from tests.test_voice_integration import ORIGIN, practice

pytestmark = pytest.mark.integration


async def test_revocation_during_stt_cannot_persist_a_capture(
    identity: LocalIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, org, started = await practice(identity)
    simulation = started["id"]
    tone = await FakeTextToSpeechAdapter().synthesize("Test")

    async def revoke(self: FakeSpeechToTextAdapter, audio: AudioCapture) -> Transcription:
        local_sql(
            f"UPDATE pein.organization_memberships SET active=false WHERE organization_id='{org}'"
        )
        return Transcription("Texto privado que ya no debe entregarse.", "fake", "test")

    monkeypatch.setattr(FakeSpeechToTextAdapter, "transcribe", revoke)
    app = create_app(Settings(llm_provider="fake", stt_provider="fake", tts_provider="fake"))
    async with (
        app.router.lifespan_context(app),
        websocket(
            app,
            f"/v1/organizations/{org}/simulations/{simulation}/voice/capture",
            ORIGIN,
        ) as socket,
    ):
        await socket.send_json({"type": "authenticate", "access_token": token})
        await socket.send_json({"type": "start", "expected_revision": 1, "mime_type": "audio/wav"})
        assert (await socket.receive_json())["type"] == "ready"
        await socket.send_bytes(tone.content)
        await socket.send_json({"type": "finish", "duration_ms": 1000})
        assert (await socket.receive_json())["type"] == "transcribing"
        denied = await socket.receive_json()
        assert denied["type"] == "error" and "Texto privado" not in denied["detail"]
    assert (
        local_sql(
            "SELECT count(*) FROM pein.simulation_voice_segments "
            f"WHERE simulation_id='{simulation}'"
        )
        == "0"
    )


async def test_disconnection_while_transcribing_cancels_the_job_before_writing(
    identity: LocalIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, org, started = await practice(identity)
    simulation = started["id"]
    tone = await FakeTextToSpeechAdapter().synthesize("Test")
    entered, cancelled = asyncio.Event(), asyncio.Event()

    async def wait(self: FakeSpeechToTextAdapter, audio: AudioCapture) -> Transcription:
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
        raise AssertionError("unreachable")

    monkeypatch.setattr(FakeSpeechToTextAdapter, "transcribe", wait)
    app = create_app(Settings(llm_provider="fake", stt_provider="fake", tts_provider="fake"))
    async with app.router.lifespan_context(app):
        async with websocket(
            app,
            f"/v1/organizations/{org}/simulations/{simulation}/voice/capture",
            ORIGIN,
        ) as socket:
            await socket.send_json({"type": "authenticate", "access_token": token})
            await socket.send_json(
                {"type": "start", "expected_revision": 1, "mime_type": "audio/wav"}
            )
            assert (await socket.receive_json())["type"] == "ready"
            await socket.send_bytes(tone.content)
            await socket.send_json({"type": "finish", "duration_ms": 1000})
            assert (await socket.receive_json())["type"] == "transcribing"
            await asyncio.wait_for(entered.wait(), 5)
        assert cancelled.is_set()
    assert (
        local_sql(
            "SELECT count(*) FROM pein.simulation_voice_segments "
            f"WHERE simulation_id='{simulation}'"
        )
        == "0"
    )
