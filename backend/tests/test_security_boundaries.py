"""Negative cases at public transports, before parsing or private work."""

import asyncio
import base64
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import jwt
import pytest
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.types import Message, Receive, Scope, Send
from starlette.websockets import WebSocketDisconnect

from app.bootstrap.application import create_app
from app.bootstrap.authentication import SessionAccess
from app.bootstrap.settings import Settings
from app.identity.domain.models import VerifiedIdentity
from app.identity.infrastructure.supabase_identity import SupabaseIdentityProvider
from app.shared.errors import AuthenticationRequired, DependencyUnavailable, RateLimitExceeded
from app.shared.http.security import SecurityLimitsMiddleware
from app.shared.security.rate_limits import MemoryRateCounter, RateGuard, RedisRateCounter
from tests.asgi_socket import websocket
from tests.test_supabase_identity import ISSUER, SECRET, claims


async def test_oversized_json_is_rejected_before_authentication(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/v1/organizations",
        content=b" " * (1024 * 1024 + 1),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "frame",
    [
        {"text": "{"},
        {"bytes": b"not JSON"},
        {"text": "[" * 6000},
    ],
    ids=["malformed-json", "binary-command", "deeply-nested-json"],
)
async def test_invalid_socket_authentication_closes_safely(
    settings: Settings, frame: dict[str, object]
) -> None:
    app = create_app(settings)
    path = f"/v1/organizations/{uuid4()}/simulations/{uuid4()}/live"
    async with websocket(app, path, "http://127.0.0.1:5173") as socket:
        await socket.incoming.put({"type": "websocket.receive", **frame})
        await socket.receive_json()
        with pytest.raises(WebSocketDisconnect) as closed:
            await socket.receive_json()
        assert closed.value.code == 4401


async def test_expired_verified_identity_cannot_open_another_transaction() -> None:
    identity = VerifiedIdentity(
        uuid4(),
        uuid4(),
        "expiry@example.test",
        datetime.now(UTC) - timedelta(seconds=1),
    )
    sessions = SessionAccess(None, None)
    with pytest.raises(AuthenticationRequired):
        async with sessions.services(identity):
            pytest.fail("Expired access must be rejected before database/provider work")


async def test_chunked_oversized_body_cannot_bypass_the_header_limit(
    client: httpx.AsyncClient,
) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        yield b'{"name":"'
        yield b"a" * 700_000
        yield b"b" * 700_000
        yield b'"}'

    response = await client.post(
        "/v1/organizations", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413


async def test_http_quota_ignores_forged_forwarded_headers_and_keeps_cors(
    settings: Settings,
) -> None:
    app = create_app(settings.model_copy(update={"rate_http_per_minute": 2}))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as api:
        for address in ("198.51.100.1", "198.51.100.2"):
            assert (
                await api.get("/v1/me", headers={"X-Forwarded-For": address})
            ).status_code == 401
        response = await api.get("/v1/me", headers={"Origin": "http://127.0.0.1:5173"})
        assert response.status_code == 429
        assert 1 <= int(response.headers["retry-after"]) <= 60
        assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert (await api.get("/health")).status_code == 200


async def test_non_json_upload_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/v1/organizations",
        content=b"<script>untrusted</script>",
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 415


async def test_invalid_content_length_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/v1/organizations",
        content=b"{}",
        headers={"Content-Type": "application/json", "Content-Length": "-1"},
    )
    assert response.status_code == 400


async def test_socket_frame_limit_applies_before_authentication(settings: Settings) -> None:
    app = create_app(settings)
    path = f"/v1/organizations/{uuid4()}/simulations/{uuid4()}/live"
    async with websocket(app, path, "http://127.0.0.1:5173") as socket:
        await socket.incoming.put({"type": "websocket.receive", "text": "x" * 32_769})
        with pytest.raises(WebSocketDisconnect) as closed:
            await socket.receive_json()
        assert closed.value.code == 1009


async def test_socket_connections_have_a_shared_address_budget(settings: Settings) -> None:
    app = create_app(settings.model_copy(update={"rate_socket_connects_per_minute": 1}))
    path = f"/v1/organizations/{uuid4()}/simulations/{uuid4()}/live"
    async with websocket(app, path, "http://127.0.0.1:5173"):
        pass
    with pytest.raises(WebSocketDisconnect) as closed:
        async with websocket(app, path, "http://127.0.0.1:5173"):
            pytest.fail("A second connection must be rejected")
    assert closed.value.code == 4429


async def test_memory_budget_is_atomic_and_recovers_after_expiry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.shared.security.rate_limits.monotonic", lambda: 100.0)
    counter = MemoryRateCounter()
    outcomes = await asyncio.gather(*(counter.hit("test", 3, 60) for _ in range(12)))
    assert outcomes.count(0) == 3
    assert outcomes.count(60) == 9
    monkeypatch.setattr("app.shared.security.rate_limits.monotonic", lambda: 161.0)
    assert await counter.hit("test", 3, 60) == 0


async def test_redis_outage_fails_closed_without_disclosing_backend_details() -> None:
    redis = Redis()
    with (
        patch.object(redis, "eval", AsyncMock(side_effect=RedisError("credential-sentinel"))),
        pytest.raises(DependencyUnavailable) as failure,
    ):
        await RateGuard(RedisRateCounter(redis), "test").check("http", "127.0.0.1", 2)
    assert "credential-sentinel" not in str(failure.value)
    await redis.aclose()


@pytest.mark.parametrize(
    "field,value",
    [
        ("exp", float("inf")),
        ("iat", True),
        ("session_id", 123),
        ("sub", 123),
        ("sub", {}),
        ("sub", []),
    ],
)
async def test_malformed_jwt_claims_never_reach_auth(field: str, value: object) -> None:
    payload = claims()
    payload[field] = value

    def unexpected(_: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid claims must not reach Auth")

    async with httpx.AsyncClient(transport=httpx.MockTransport(unexpected)) as client:
        with pytest.raises(AuthenticationRequired):
            await SupabaseIdentityProvider(client, ISSUER, "public").verify(
                jwt.encode(payload, SECRET, algorithm="HS256")
            )


async def test_deep_jwt_payload_cannot_escape_the_authentication_boundary() -> None:
    def encoded(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode()

    token = ".".join(
        (
            encoded(json.dumps({"alg": "HS256"}).encode()),
            encoded(b"[" * 3000 + b"]" * 3000),
            encoded(b"untrusted-signature"),
        )
    )
    async with httpx.AsyncClient() as client:
        with pytest.raises(AuthenticationRequired):
            await SupabaseIdentityProvider(client, ISSUER, "public").verify(token)


async def test_private_server_failure_is_generic_uncacheable_and_does_not_log_secrets(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    app = create_app(settings)

    @app.get("/v1/security-test")
    async def fail() -> None:
        raise RuntimeError("credential-sentinel")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as api:
        response = await api.get("/v1/security-test")
    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert "credential-sentinel" not in response.text
    captured = capsys.readouterr()
    assert "credential-sentinel" not in captured.out + captured.err


@pytest.mark.parametrize(
    "overrides",
    [
        {"cors_origins": ("http://app.example.test",)},
        {"supabase_url": "http://127.0.0.1:15421"},
        {"redis_url": None},
    ],
)
def test_production_refuses_insecure_auth_origins_or_unshared_budgets(
    overrides: dict[str, object],
) -> None:
    values = {
        "environment": "production",
        "redis_url": "redis://localhost:6379/0",
        "cors_origins": ("https://app.example.test",),
        **overrides,
    }
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)  # type: ignore[arg-type]


async def test_identity_budget_survives_token_session_changes() -> None:
    sessions = SessionAccess(
        None, None, security=RateGuard(MemoryRateCounter(), "test"), identity_limit=1
    )
    subject = uuid4()
    for index in range(2):
        identity = VerifiedIdentity(
            subject, uuid4(), "quota@example.test", datetime.now(UTC) + timedelta(minutes=5)
        )
        with pytest.raises(DependencyUnavailable if index == 0 else RateLimitExceeded):
            async with sessions.services(identity):
                pytest.fail("No database should be opened")


@pytest.mark.parametrize("content", [b"[" * 6000, b'{"n":NaN}', b'{"n":1e900}', b'{"n":1,"n":2}'])
async def test_ambiguous_or_deep_http_json_is_rejected_without_server_failure(
    client: httpx.AsyncClient, content: bytes
) -> None:
    response = await client.post(
        "/v1/organizations", content=content, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 400
    assert response.headers["cache-control"] == "no-store"


async def test_slow_body_times_out_before_private_work(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.shared.http.security.BODY_READ_TIMEOUT_SECONDS", 0.01)

    async def chunks() -> AsyncIterator[bytes]:
        yield b"{"
        await asyncio.sleep(0.1)
        yield b"}"

    response = await client.post(
        "/v1/organizations", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 408


async def test_unexpected_socket_failure_closes_without_exposing_exception_text(
    capsys: pytest.CaptureFixture[str],
) -> None:
    messages: list[Message] = []

    async def broken(scope: Scope, receive: Receive, send: Send) -> None:
        await receive()
        await send({"type": "websocket.accept"})
        raise RuntimeError("credential-sentinel")

    async def send(message: Message) -> None:
        messages.append(message)

    middleware = SecurityLimitsMiddleware(
        broken, RateGuard(MemoryRateCounter(), "test"), 20, 20, 20
    )
    scope: Scope = {
        "type": "websocket",
        "path": "/v1/test",
        "headers": [],
        "client": ("127.0.0.1", 1),
    }
    await middleware(scope, AsyncMock(return_value={"type": "websocket.connect"}), send)
    assert messages[-1]["type"] == "websocket.close" and messages[-1]["code"] == 1011
    assert "credential-sentinel" not in str(messages)
    captured = capsys.readouterr()
    assert "credential-sentinel" not in captured.out + captured.err
