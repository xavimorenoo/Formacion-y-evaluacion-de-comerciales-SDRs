from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import jwt
import pytest

from app.identity.infrastructure.supabase_identity import SupabaseIdentityProvider
from app.shared.errors import AuthenticationRequired, DependencyUnavailable

ISSUER = "https://auth.example.test/auth/v1"
SECRET = "test-only-signing-key-with-more-than-thirty-two-bytes"


def claims() -> dict[str, object]:
    now = datetime.now(UTC)
    return {
        "sub": str(uuid4()),
        "session_id": str(uuid4()),
        "iss": ISSUER,
        "aud": "authenticated",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "role": "authenticated",
    }


async def test_hs256_requires_auth_server_verification_and_ignores_editable_roles() -> None:
    payload = claims()
    payload["user_metadata"] = {"role": "SuperAdmin"}
    token = jwt.encode(payload, SECRET, algorithm="HS256")
    calls: list[str] = []

    def verify(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        assert request.headers["Authorization"] == "Bearer " + token
        return httpx.Response(
            200,
            json={
                "id": payload["sub"],
                "email": "person@example.test",
                "email_confirmed_at": "2026-01-01T00:00:00Z",
                "user_metadata": {"role": "SuperAdmin"},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(verify)) as client:
        identity = await SupabaseIdentityProvider(client, ISSUER, "public-test-key").verify(token)
    assert str(identity.subject) == payload["sub"]
    assert identity.email == "person@example.test"
    assert calls == ["/auth/v1/user"]
    assert not hasattr(identity, "roles")


@pytest.mark.parametrize(
    "field,value",
    [
        ("iss", "https://other.example.test/auth/v1"),
        ("aud", "service_role"),
        ("exp", 1),
        ("sub", "not-a-uuid"),
        ("session_id", "not-a-session"),
        ("role", "service_role"),
    ],
)
async def test_invalid_claims_are_rejected_before_network_io(field: str, value: object) -> None:
    payload = claims()
    payload[field] = value

    def unexpected(_: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid claims must not reach Auth")

    async with httpx.AsyncClient(transport=httpx.MockTransport(unexpected)) as client:
        with pytest.raises(AuthenticationRequired):
            await SupabaseIdentityProvider(client, ISSUER, "public").verify(
                jwt.encode(payload, SECRET, algorithm="HS256")
            )


async def test_untrusted_signature_is_never_accepted_from_decoded_claims_alone() -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(401, json={"message": "invalid signature"})
        )
    ) as client:
        with pytest.raises(AuthenticationRequired):
            await SupabaseIdentityProvider(client, ISSUER, "public").verify(
                jwt.encode(claims(), SECRET, algorithm="HS256")
            )


async def test_unsigned_token_is_rejected() -> None:
    async with httpx.AsyncClient() as client:
        with pytest.raises(AuthenticationRequired):
            await SupabaseIdentityProvider(client, ISSUER, "public").verify(
                jwt.encode(claims(), key="", algorithm="none")
            )


async def test_auth_failure_is_explicit_and_does_not_authenticate() -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(503))
    ) as client:
        with pytest.raises(DependencyUnavailable):
            await SupabaseIdentityProvider(client, ISSUER, "public").verify(
                jwt.encode(claims(), SECRET, algorithm="HS256")
            )
