"""A shared, expiring reservation for the pilot's single concurrent call."""

import logging
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from typing import cast
from uuid import uuid4

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.shared.errors import Conflict, DependencyUnavailable

_KEY = "pein:voice:continuous:slot"
_RELEASE_IF_OWNER = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


class RedisVoiceSlot:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    @asynccontextmanager
    async def reserve(self, seconds: int) -> AsyncIterator[None]:
        owner = uuid4().hex
        try:
            acquired = await cast(
                Awaitable[bool | None], self._redis.set(_KEY, owner, nx=True, ex=seconds)
            )
        except RedisError as error:
            raise DependencyUnavailable(
                "La voz en directo no está disponible. Continúa por texto."
            ) from error
        if not acquired:
            raise Conflict("Hay otra llamada de voz en directo. Puedes practicar por texto.")
        try:
            yield
        finally:
            try:
                await cast(Awaitable[int], self._redis.eval(_RELEASE_IF_OWNER, 1, _KEY, owner))
            except RedisError:
                logging.getLogger("pein.voice").warning("voice.slot.release_failed")
