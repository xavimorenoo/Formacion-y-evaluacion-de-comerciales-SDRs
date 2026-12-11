import asyncio
from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from starlette.websockets import WebSocketDisconnect

from app.bootstrap import ai as ai_bootstrap
from app.bootstrap import application as bootstrap
from app.bootstrap.settings import Settings
from app.bootstrap.speech import SpeechProviders
from app.shared.telemetry.ai import AIObserver
from tests.asgi_socket import Socket, websocket
from tests.local_identity import LocalIdentity, local_sql
from tests.test_voice_integration import ORIGIN, practice
from tests.test_voice_integration import identity as identity

pytestmark = pytest.mark.integration


async def send_voice_turn(socket: Socket, revision: int) -> str:
    await socket.send_bytes(bytes(8_000))
    command = str(uuid4())
    await socket.send_json({"type": "turn", "command_id": command, "expected_revision": revision})
    assert await socket.receive_json() == {"type": "state", "state": "transcribing"}
    return command


async def receive_audio(socket: Socket, command: str) -> float:
    assert await socket.receive_json() == {"type": "state", "state": "thinking"}
    reply = await socket.receive_json()
    assert reply["type"] == "reply" and reply["command_id"] == command
    wav = bytearray()
    while len(wav) < reply["byte_count"]:
        frame = await asyncio.wait_for(socket.outgoing.get(), 10)
        wav.extend(frame["bytes"])
    assert len(wav) == reply["byte_count"] and wav[:4] == b"RIFF"
    assert await socket.receive_json() == {"type": "reply_end", "command_id": command}
    return float(reply["duration_ms"]) / 1000


async def receive_reply(socket: Socket, revision: int, completed: bool) -> dict[str, Any]:
    command = await send_voice_turn(socket, revision)
    duration = await receive_audio(socket, command)
    if completed:
        await asyncio.sleep(duration)
    await socket.send_json({"type": "playback", "command_id": command, "completed": completed})
    result = await socket.receive_json()
    assert result["type"] == "session"
    return dict(result["session"])


async def test_live_voice_is_private_single_call_and_only_commits_played_reply(
    identity: LocalIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, organization, started = await practice(identity)
    foreign, _ = await identity.account()
    base = f"/v1/organizations/{organization}/simulations/{started['id']}/voice"
    embedding_calls: list[tuple[str, ...]] = []

    class FakeEmbeddings:
        def __init__(self, client: httpx.AsyncClient, base_url: str, model: str) -> None:
            pass

        async def embed(self, inputs: Sequence[str]) -> tuple[tuple[float, ...], ...]:
            embedding_calls.append(tuple(inputs))
            return tuple((1.0, 0.0) for _ in inputs)

    def fake_speech(settings: Settings, observer: AIObserver | None = None) -> SpeechProviders:
        return SpeechProviders(
            settings.model_copy(update={"stt_provider": "fake", "tts_provider": "fake"}), observer
        )

    monkeypatch.setattr(ai_bootstrap, "OpenAICompatibleVoiceEmbeddings", FakeEmbeddings)
    monkeypatch.setattr(bootstrap, "SpeechProviders", fake_speech)
    app = bootstrap.create_app(
        Settings(
            voice_embeddings_model="multilingual-e5-small",
            voice_embeddings_base_url="https://model.example.test/v1",
            stt_provider="compatible",
            stt_model="test",
            stt_base_url="https://model.example.test/v1",
            tts_provider="compatible",
            tts_model="test",
            tts_base_url="https://model.example.test/v1",
            realtime_voice_organizations=(UUID(organization),),
        )
    )
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api,
    ):
        configuration = await api.get(base + "/config", headers=identity.headers(token))
        assert configuration.json()["realtime_enabled"] is True
        assert (await api.get(base + "/config", headers=identity.headers(foreign))).status_code in {
            403,
            404,
        }
        with pytest.raises(WebSocketDisconnect):
            async with websocket(app, base + "/live", "https://foreign.test"):
                pytest.fail("A foreign origin was accepted")
        async with websocket(app, base + "/live", ORIGIN) as outsider:
            await outsider.send_json({"type": "authenticate", "access_token": foreign})
            assert (await outsider.receive_json())["type"] == "error"
        async with websocket(app, base + "/live", ORIGIN) as socket:
            auth = {"type": "authenticate", "access_token": token}
            await socket.send_json(auth)
            assert await socket.receive_json() == {
                "type": "ready",
                "revision": 1,
                "input_sample_rate": 16_000,
            }
            assert len(embedding_calls) == 1
            assert all(text.startswith("passage: ") for text in embedding_calls[0])
            async with websocket(app, base + "/live", ORIGIN) as duplicate:
                await duplicate.send_json(auth)
                assert (await duplicate.receive_json())["type"] == "error"
            assert len(embedding_calls) == 1
            interrupted = await receive_reply(socket, 1, completed=False)
            assert len(embedding_calls) == 2
            assert len(embedding_calls[1]) == 1
            assert embedding_calls[1][0].startswith("query: ")
            assert interrupted["revision"] == 2
            assert [turn["speaker"] for turn in interrupted["turns"]] == ["SDR"]
            delivered = await receive_reply(socket, 2, completed=True)
            assert delivered["revision"] == 3
            assert [turn["speaker"] for turn in delivered["turns"]] == ["SDR", "SDR", "PROSPECT"]
            await socket.send_json({"type": "stop"})
            with pytest.raises(WebSocketDisconnect) as stopped:
                await socket.receive_json()
            assert stopped.value.code == 1000
        async with websocket(app, base + "/live", ORIGIN) as disconnected:
            await disconnected.send_json(auth)
            assert (await disconnected.receive_json())["revision"] == 3
            command = await send_voice_turn(disconnected, 3)
            await receive_audio(disconnected, command)
            # The network closes while an unacknowledged reply is in flight.
        current = await api.get(base.removesuffix("/voice"), headers=identity.headers(token))
        assert current.json()["revision"] == 4
        assert [turn["speaker"] for turn in current.json()["turns"]] == [
            "SDR",
            "SDR",
            "PROSPECT",
            "SDR",
        ]
        async with websocket(app, base + "/live", ORIGIN) as hanging:
            await hanging.send_json(auth)
            assert (await hanging.receive_json())["revision"] == 4
            command = await send_voice_turn(hanging, 4)
            # Hang up while the server is still transcribing or preparing the reply.
            await hanging.send_json({"type": "hangup"})
            await receive_audio(hanging, command)
            ended = await hanging.receive_json()
            assert ended["type"] == "session" and ended["session"]["status"] == "ENDED"
            assert ended["session"]["revision"] == 6
            assert [turn["speaker"] for turn in ended["session"]["turns"]] == [
                "SDR",
                "SDR",
                "PROSPECT",
                "SDR",
                "SDR",
            ]
            with pytest.raises(WebSocketDisconnect) as closed:
                await hanging.receive_json()
            assert closed.value.code == 1000
    simulation = started["id"]
    assert (
        local_sql(
            "SELECT count(*) FROM pein.simulation_events "
            f"WHERE simulation_id = '{simulation}' AND event_type = 'ProspectPlaybackInterrupted'"
        )
        == "3"
    )
