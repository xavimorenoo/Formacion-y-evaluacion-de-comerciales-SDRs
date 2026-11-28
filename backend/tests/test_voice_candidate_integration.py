import pytest

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.voice.infrastructure.fake import FakeTextToSpeechAdapter
from tests.asgi_socket import websocket
from tests.local_identity import LocalIdentity, local_sql
from tests.test_coaching_integration import Practice
from tests.test_coaching_integration import practice as practice
from tests.test_hiring_integration import invite
from tests.test_simulation_integration import identity as identity

pytestmark = pytest.mark.integration
ORIGIN = "http://127.0.0.1:5173"


async def test_candidate_voice_is_limited_to_assigned_call_and_revocation(
    identity: LocalIdentity,
    practice: Practice,
) -> None:
    token, profile = await identity.account()
    invitation = await invite(identity, practice, profile["email"])
    accepted = await identity.api.post(
        "/v1/hiring/accept",
        headers=identity.headers(token),
        json={"token": invitation["token"]},
    )
    assert accepted.status_code == 200
    assessment = accepted.json()
    base = f"/v1/organizations/{practice.tenant}"
    start_url = base + f"/hiring/{assessment['id']}/slots/{assessment['slots'][0]['id']}/start"
    started = await identity.api.post(
        start_url,
        headers=identity.headers(token),
        json={"pain_hypothesis": "Proceso a revisar."},
    )
    assert started.status_code == 201, started.text
    simulation = started.json()["simulation_id"]
    tone = await FakeTextToSpeechAdapter().synthesize("Test")
    app = create_app(Settings(llm_provider="fake", stt_provider="fake", tts_provider="fake"))
    path = base + f"/simulations/{simulation}/voice/capture"
    async with app.router.lifespan_context(app):
        async with websocket(app, path, ORIGIN) as socket:
            await socket.send_json({"type": "authenticate", "access_token": token})
            await socket.send_json(
                {"type": "start", "expected_revision": 1, "mime_type": "audio/wav"}
            )
            assert (await socket.receive_json())["type"] == "ready"
            await socket.send_bytes(tone.content)
            await socket.send_json({"type": "finish", "duration_ms": 1000})
            assert (await socket.receive_json())["type"] == "transcribing"
            assert (await socket.receive_json())["type"] == "transcript"
        forbidden = await identity.api.get(
            base + f"/simulations/{simulation}/voice/config",
            headers=identity.headers(practice.token),
        )
        assert forbidden.status_code == 404
        revoked = await identity.api.patch(
            base + f"/hiring/{assessment['id']}/revoke",
            headers=identity.headers(practice.token),
        )
        assert revoked.status_code == 200
        async with websocket(app, path, ORIGIN) as socket:
            await socket.send_json({"type": "authenticate", "access_token": token})
            await socket.send_json(
                {"type": "start", "expected_revision": 1, "mime_type": "audio/wav"}
            )
            assert (await socket.receive_json())["type"] == "error"
    assert (
        local_sql(
            "SELECT count(*) FROM pein.simulation_voice_segments "
            f"WHERE simulation_id='{simulation}'"
        )
        == "1"
    )
