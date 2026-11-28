import json
from unittest.mock import patch

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.identity.infrastructure.supabase_identity import SupabaseIdentityProvider
from app.shared.errors import AuthenticationRequired
from tests.test_supabase_identity import ISSUER, claims


async def test_asymmetric_signature_cache_rotation_and_forgery() -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    replacement = ec.generate_private_key(ec.SECP256R1())
    payload = claims()
    calls: list[str] = []
    rotated = False

    def response(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("jwks.json"):
            jwk = json.loads(
                jwt.algorithms.ECAlgorithm.to_jwk(
                    replacement.public_key() if rotated else key.public_key()
                )
            )
            jwk.update({"kid": "next" if rotated else "first", "alg": "ES256", "use": "sig"})
            return httpx.Response(200, json={"keys": [jwk]})
        return httpx.Response(
            200,
            json={
                "id": payload["sub"],
                "email": "a@example.test",
                "email_confirmed_at": "2026-01-01T00:00:00Z",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
        provider = SupabaseIdentityProvider(client, ISSUER, "public")
        valid = jwt.encode(payload, key, algorithm="ES256", headers={"kid": "first"})
        with patch("app.identity.infrastructure.jwks.monotonic", return_value=100):
            await provider.verify(valid)
            await provider.verify(valid)
            forged = jwt.encode(payload, replacement, algorithm="ES256", headers={"kid": "first"})
            with pytest.raises(AuthenticationRequired):
                await provider.verify(forged)
        assert sum(path.endswith("jwks.json") for path in calls) == 1
        assert calls.count("/auth/v1/user") == 2  # Forged signatures never reach /user.
        rotated = True
        with patch("app.identity.infrastructure.jwks.monotonic", return_value=106):
            await provider.verify(
                jwt.encode(payload, replacement, algorithm="ES256", headers={"kid": "next"})
            )
        assert sum(path.endswith("jwks.json") for path in calls) == 2
