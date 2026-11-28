"""Dramatiq transport adapter; queue messages contain only a job UUID."""

import asyncio
from collections.abc import Callable
from uuid import UUID


class DramatiqJobQueue:
    def __init__(self, send: Callable[[str], object]) -> None:
        self._send = send

    async def enqueue_evaluation(self, job_id: UUID) -> None:
        await asyncio.to_thread(self._send, str(job_id))
