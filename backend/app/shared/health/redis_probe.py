"""Redis connectivity at the infrastructure boundary."""

from collections.abc import Awaitable
from typing import cast

from redis.asyncio import Redis

from app.shared.health.readiness import DependencyStatus


class RedisProbe:
    def __init__(self, client: Redis) -> None:
        self._client = client

    async def check(self) -> DependencyStatus:
        # redis-py's shared command mixin also describes its synchronous client.
        return DependencyStatus("redis", await cast(Awaitable[bool], self._client.ping()))
