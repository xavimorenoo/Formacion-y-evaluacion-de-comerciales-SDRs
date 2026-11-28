import asyncio
from time import monotonic
from typing import Any

import httpx
import jwt

from app.shared.errors import AuthenticationRequired, DependencyUnavailable


class SigningKeys:
    def __init__(self, client: httpx.AsyncClient, issuer: str) -> None:
        self._client = client
        self._url = issuer + "/.well-known/jwks.json"
        self._keys: dict[str, jwt.PyJWK] = {}
        self._loaded_at = float("-inf")
        self._lock = asyncio.Lock()

    async def get(self, key_id: str, algorithm: str) -> Any:
        async with self._lock:
            age = monotonic() - self._loaded_at
            # Refresh for rotation, bounded to one request per five seconds for unknown kids.
            if age > 300 or (key_id not in self._keys and age > 5):
                try:
                    response = await self._client.get(self._url)
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ValueError("Invalid JWKS response")
                    keys = jwt.PyJWKSet.from_dict(payload).keys
                except (httpx.HTTPError, ValueError, jwt.PyJWTError, RecursionError) as error:
                    raise DependencyUnavailable(
                        "No se pueden verificar las claves de acceso."
                    ) from error
                self._keys = {key.key_id: key for key in keys if key.key_id is not None}
                self._loaded_at = monotonic()
            key = self._keys.get(key_id)
            if key is None or key.algorithm_name != algorithm:
                raise AuthenticationRequired("La firma de acceso no es válida.")
            return key.key
