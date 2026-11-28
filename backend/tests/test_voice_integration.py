from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text
from starlette.websockets import WebSocketDisconnect

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.shared.persistence.context import set_context
from app.shared.persistence.database import Database
from app.voice.infrastructure.fake import FakeTextToSpeechAdapter
from tests.asgi_socket import websocket
from tests.local_identity import LocalIdentity, local_sql
from tests.test_scenario_integration import identity as identity

pytestmark = pytest.mark.integration
ORIGIN = "http://127.0.0.1:5173"


async def practice(identity: LocalIdentity) -> tuple[str, str, dict[str, Any]]:
    token, _ = await identity.account()
    organization = await identity.organization(token)
    org = organization["id"]
    headers = identity.headers(token)
    created = await identity.api.post(
        f"/v1/organizations/{org}/scenarios",
        headers=headers,
        json={
            "title": "Voz local",
            "description": "Practicar descubrimiento mediante conversación por voz.",
        },
    )
    assert created.status_code == 201, created.text
    published = await identity.api.post(
        f"/v1/organizations/{org}/scenarios/{created.json()['id']}/publish",
        headers=headers,
        json={"revision": 1},
    )
    assert published.status_code == 201, published.text
    started = await identity.api.post(
        f"/v1/organizations/{org}/simulations",
        headers=headers,
        json={
            "scenario_version_id": published.json()["id"],
            "pain_hypothesis": "Proceso manual a revisar.",
        },
    )
    assert started.status_code == 201, started.text
    return token, org, started.json()


async def test_stream_review_attachment_tts_privacy_and_rls(identity: LocalIdentity) -> None:
    token, org, started = await practice(identity)
    simulation = started["id"]
    base = f"/v1/organizations/{org}/simulations/{simulation}"
    tone = await FakeTextToSpeechAdapter().synthesize("Test")
    app = create_app(Settings(llm_provider="fake", stt_provider="fake", tts_provider="fake"))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as browser,
    ):
        async with websocket(app, base + "/voice/capture", ORIGIN) as socket:
            await socket.send_json({"type": "authenticate", "access_token": token})
            await socket.send_json(
                {"type": "start", "expected_revision": 1, "mime_type": "audio/wav"}
            )
            assert (await socket.receive_json())["type"] == "ready"
            await socket.send_bytes(tone.content[:3000])
            await socket.send_bytes(tone.content[3000:])
            await socket.send_json({"type": "finish", "duration_ms": 1000})
            assert (await socket.receive_json())["type"] == "transcribing"
            transcript = await socket.receive_json()
            assert transcript["type"] == "transcript" and transcript["confidence"] is None
        current = (await browser.get(base, headers=identity.headers(token))).json()
        assert current["revision"] == 1 and current["turns"] == []
        command = str(uuid4())
        async with websocket(app, base + "/live", ORIGIN) as socket:
            await socket.send_json({"type": "authenticate", "access_token": token})
            assert (await socket.receive_json())["type"] == "ready"
            payload = {
                "type": "turn",
                "command_id": command,
                "expected_revision": 1,
                "text": "Hola, ¿cómo gestionáis este proceso?",
                "voice_capture_id": transcript["capture_id"],
            }
            await socket.send_json(payload)
            confirmed = await socket.receive_json()
            assert confirmed["type"] == "session", confirmed
            session = confirmed["session"]
            assert session["revision"] == 2 and len(session["turns"]) == 2
            await socket.send_json(payload)
            assert (await socket.receive_json())["session"]["revision"] == 2
            await socket.send_json(dict(payload, command_id=str(uuid4()), expected_revision=2))
            assert (await socket.receive_json())["type"] == "error"
        prospect = session["turns"][-1]["id"]
        speech = await browser.get(
            base + f"/voice/speech/{prospect}", headers=identity.headers(token)
        )
        assert speech.status_code == 200 and speech.content.startswith(b"RIFF")
        assert speech.headers["cache-control"] == "no-store"
        assert speech.headers["x-audio-duration-ms"] == "250"
        await app.state.telemetry.flush()
        telemetry = await browser.get(
            f"/v1/organizations/{org}/observability/ai-runs", headers=identity.headers(token)
        )
        assert telemetry.status_code == 200
        voice_runs = [
            item
            for item in telemetry.json()["items"]
            if item["operation"] in {"speech_to_text", "text_to_speech"}
        ]
        assert {item["operation"] for item in voice_runs} == {"speech_to_text", "text_to_speech"}
        assert all(item["prompt_hash"] is None and item["cost"] is None for item in voice_runs)
        assert "Hola, ¿cómo gestionáis" not in telemetry.text
        other_token, _ = await identity.account()
        for endpoint in ("/voice/config", f"/voice/speech/{prospect}"):
            assert (
                await browser.get(base + endpoint, headers=identity.headers(other_token))
            ).status_code in {403, 404}
        sdr = session["turns"][0]["id"]
        assert (
            await browser.get(base + f"/voice/speech/{sdr}", headers=identity.headers(token))
        ).status_code == 404
    UUID(transcript["capture_id"])
    assert (
        local_sql(
            "SELECT count(*) FROM pein.simulation_voice_segments "
            f"WHERE simulation_id='{simulation}'"
        )
        == "2"
    )
    assert (
        local_sql(
            "SELECT command_id FROM pein.simulation_voice_segments "
            f"WHERE id='{transcript['capture_id']}'"
        )
        == command
    )
    assert (
        local_sql(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema='pein' "
            "AND table_name='simulation_voice_segments' AND data_type='bytea'"
        )
        == "0"
    )
    assert (
        local_sql(
            "SELECT relrowsecurity AND relforcerowsecurity FROM pg_class "
            "WHERE oid='pein.simulation_voice_segments'::regclass"
        )
        == "t"
    )
    assert (
        local_sql(
            "SELECT has_table_privilege('anon','pein.simulation_voice_segments','SELECT') OR "
            "has_table_privilege('authenticated','pein.simulation_voice_segments','SELECT') OR "
            "has_table_privilege('service_role','pein.simulation_voice_segments','SELECT')"
        )
        == "f"
    )
    settings = Settings()
    assert settings.database_url is not None
    database = Database(settings.database_url.get_secret_value())
    try:
        async with database.sessions() as sql, sql.begin():
            await set_context(sql, organization_id=org, membership_id="")
            assert (
                await sql.execute(text("SELECT count(*) FROM pein.simulation_voice_segments"))
            ).scalar_one() == 0
            rights = await sql.execute(
                text(
                    "SELECT has_column_privilege(current_user,'pein.simulation_voice_segments',"
                    "'text','UPDATE'), has_table_privilege(current_user,"
                    "'pein.simulation_voice_segments','DELETE')"
                )
            )
            assert rights.one() == (False, False)
    finally:
        await database.close()


async def test_socket_rejects_origin_auth_frame_and_size_before_provider(
    identity: LocalIdentity,
) -> None:
    token, org, started = await practice(identity)
    simulation = started["id"]
    base = f"/v1/organizations/{org}/simulations/{simulation}/voice/capture"
    app = create_app(Settings(llm_provider="fake", stt_provider="fake", tts_provider="fake"))
    async with app.router.lifespan_context(app):
        with pytest.raises(WebSocketDisconnect):
            async with websocket(app, base, "https://foreign.test"):
                pass
        async with websocket(app, base, ORIGIN) as socket:
            await socket.send_bytes(b"unexpected authentication")
            assert (await socket.receive_json())["type"] == "error"
        async with websocket(app, base, ORIGIN) as socket:
            await socket.send_json({"type": "authenticate", "access_token": "invalid"})
            await socket.send_json(
                {"type": "start", "expected_revision": 1, "mime_type": "audio/wav"}
            )
            assert (await socket.receive_json())["type"] == "error"
        async with websocket(app, base, ORIGIN) as socket:
            await socket.send_json({"type": "authenticate", "access_token": token})
            await socket.send_json(
                {"type": "start", "expected_revision": 1, "mime_type": "audio/webm"}
            )
            assert (await socket.receive_json())["type"] == "ready"
            await socket.send_bytes(b"0" * (64 * 1024 + 1))
            assert (await socket.receive_json())["type"] == "error"
    assert (
        local_sql(
            "SELECT count(*) FROM pein.simulation_voice_segments "
            f"WHERE simulation_id='{simulation}'"
        )
        == "0"
    )
