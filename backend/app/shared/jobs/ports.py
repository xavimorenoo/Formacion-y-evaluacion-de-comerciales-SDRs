from typing import Protocol
from uuid import UUID


class JobQueuePort(Protocol):
    async def enqueue_evaluation(self, job_id: UUID) -> None: ...
