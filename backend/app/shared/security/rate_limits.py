"""Short-lived shared budgets; no tokens, request bodies or raw addresses in keys."""

import asyncio
import hashlib
import math
from collections import OrderedDict
from collections.abc import Awaitable
from time import monotonic
from typing import Protocol, cast

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.shared.errors import DependencyUnavailable, RateLimitExceeded


class RateCounter(Protocol):
    async def hit(self, key: str, limit: int, window_seconds: int) -> int:
        """Return zero when allowed, otherwise seconds until retry."""
        ...


class RateGuard:
    def __init__(self, counter: RateCounter, namespace: str) -> None:
        self._counter, self._namespace = counter, namespace

    async def check(self, bucket: str, identity: str, limit: int) -> None:
        digest = hashlib.sha256(identity.encode()).hexdigest()
        retry = await self._counter.hit(
            f"pein:limits:{self._namespace}:{bucket}:{digest}", limit, 60
        )
        if retry:
            raise RateLimitExceeded(retry)


class RedisRateCounter:
    # Increment and expiry are atomic across all API processes. No sliding TTL on abuse.
    _SCRIPT = """
        local count = redis.call('INCR', KEYS[1])
        local ttl = redis.call('PTTL', KEYS[1])
        if ttl < 0 then
            redis.call('PEXPIRE', KEYS[1], ARGV[1])
            ttl = tonumber(ARGV[1])
        end
        return {count, ttl}
    """

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, limit: int, window_seconds: int) -> int:
        try:
            count, ttl = await cast(
                Awaitable[list[int]], self._redis.eval(self._SCRIPT, 1, key, window_seconds * 1000)
            )
            return max(1, math.ceil(int(ttl) / 1000)) if int(count) > limit else 0
        except (RedisError, OSError, TimeoutError, ValueError, TypeError) as error:
            raise DependencyUnavailable("El control de acceso no está disponible.") from error


class MemoryRateCounter:
    """Bounded fallback for tests/development only; production requires Redis."""

    def __init__(self) -> None:
        self._entries: OrderedDict[str, tuple[int, float]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def hit(self, key: str, limit: int, window_seconds: int) -> int:
        async with self._lock:
            now = monotonic()
            while self._entries and next(iter(self._entries.values()))[1] <= now:
                self._entries.popitem(last=False)
            count, expires = self._entries.get(key, (0, now + window_seconds))
            if expires <= now:
                count, expires = 0, now + window_seconds
            if count >= limit:
                return max(1, math.ceil(expires - now))
            if key not in self._entries and len(self._entries) >= 10_000:
                raise DependencyUnavailable("El control de acceso está ocupado.")
            self._entries[key] = (count + 1, expires)
            return 0
