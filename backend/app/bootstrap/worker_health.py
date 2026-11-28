"""Send a unique probe through Redis and wait for the worker acknowledgement."""

import asyncio
from uuid import uuid4

from app.bootstrap.async_runtime import run_async
from app.bootstrap.worker import health_probe, redis_url
from app.shared.jobs.worker_probe import wait_for_probe


async def check_worker() -> None:
    probe_id = uuid4()
    await asyncio.to_thread(health_probe.send, str(probe_id))
    await wait_for_probe(redis_url, probe_id)
    print("Worker queue round trip: OK")


if __name__ == "__main__":
    run_async(check_worker())
