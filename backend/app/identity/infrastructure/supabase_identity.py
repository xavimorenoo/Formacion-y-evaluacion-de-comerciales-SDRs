import math
from datetime import UTC, datetime
from uuid import UUID

import httpx
import jwt

from app.identity.domain.models import VerifiedIdentity
from app.identity.infrastructure.jwks import SigningKeys
from app.shared.errors import AuthenticationRequired, DependencyUnavailable


class SupabaseIdentityProvider:
    def __init__(self, client: httpx.AsyncClient, issuer: str, publishable_key: str) -> None:
        self._client = client
        self._issuer = issuer.rstrip("/")
        self._publishable_key = publishable_key
        self._keys = SigningKeys(client, self._issuer)

    async def verify(self, token: str) -> VerifiedIdentity:
        if len(token) > 16_384:
            raise AuthenticationRequired("La sesión no es válida.")
        try:
            header = jwt.get_unverified_header(token)
            algorithm = header.get("alg")
            if algorithm not in {"HS256", "ES256", "RS256"}:
                raise AuthenticationRequired("Algoritmo de acceso no permitido.")
            key = (
                ""
                if algorithm == "HS256"
                else await self._keys.get(str(header.get("kid", "")), algorithm)
            )
            # HS256 signatures are verified by Supabase /user, never by a copied shared secret.
            claims = jwt.decode(
                token,
                key=key,
                algorithms=[algorithm],
                issuer=self._issuer,
                audience="authenticated",
                options={
                    "verify_signature": algorithm != "HS256",
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                    "require": ["sub", "iss", "aud", "exp", "iat", "session_id"],
                },
            )
            for field in ("exp", "iat", "nbf"):
                value = claims.get(field)
                if field == "nbf" and value is None:
                    continue
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                ):
                    raise AuthenticationRequired("La sesión no es válida.")
            expires_at = datetime.fromtimestamp(claims["exp"], UTC)
            if not isinstance(claims["sub"], str):
                raise AuthenticationRequired("La sesión no es válida.")
            subject = UUID(claims["sub"])
            if not isinstance(claims["session_id"], str):
                raise AuthenticationRequired("La sesión no es válida.")
            session_id = UUID(claims["session_id"])
            if claims.get("role") != "authenticated":
                raise AuthenticationRequired("La sesión no pertenece a un usuario.")
            response = await self._client.get(
                self._issuer + "/user",
                headers={"apikey": self._publishable_key, "Authorization": "Bearer " + token},
            )
            if response.status_code in {401, 403}:
                raise AuthenticationRequired("La sesión ha caducado o no es válida.")
            response.raise_for_status()
            user = response.json()
            if not isinstance(user, dict):
                raise AuthenticationRequired("La respuesta de identidad no es válida.")
            if (
                not isinstance(user.get("id"), str)
                or UUID(user["id"]) != subject
                or not user.get("email_confirmed_at")
                or user.get("is_anonymous", False)
            ):
                raise AuthenticationRequired("Confirma tu correo para acceder.")
            email = user.get("email")
            if not isinstance(email, str) or not email:
                raise AuthenticationRequired("La cuenta no tiene un correo válido.")
            return VerifiedIdentity(subject, session_id, email, expires_at)
        except (
            jwt.PyJWTError,
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
            OSError,
            RecursionError,
        ) as error:
            raise AuthenticationRequired("La sesión no es válida.") from error
        except httpx.HTTPError as error:
            raise DependencyUnavailable(
                "El servicio de autenticación no está disponible."
            ) from error
