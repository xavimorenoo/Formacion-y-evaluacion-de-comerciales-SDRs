"""Technical probe used to verify queue consumption, not a business job model."""

from collections.abc import Awaitable
from typing import cast
from uuid import UUID

from redis.asyncio import Redis


def probe_key(probe_id: UUID) -> str:
    return f"pein:worker:probe:{probe_id}"


async def acknowledge_probe(redis_url: str, probe_id: UUID) -> None:
    async with (
        Redis.from_url(redis_url, decode_responses=True) as client,
        client.pipeline(transaction=True) as pipeline,
    ):
        pipeline.rpush(probe_key(probe_id), "ok")
        pipeline.expire(probe_key(probe_id), 60)
        await pipeline.execute()


async def wait_for_probe(redis_url: str, probe_id: UUID) -> None:
    async with Redis.from_url(redis_url, decode_responses=True, socket_timeout=9) as client:
        # The asynchronous client always returns an awaitable; the mixin also types sync Redis.
        response = await cast(
            Awaitable[list[str] | None], client.blpop(probe_key(probe_id), timeout=8)
        )
        if response is None or response[1] != "ok":
            raise TimeoutError("Worker did not acknowledge the queued health probe")
