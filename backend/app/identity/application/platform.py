from typing import Protocol
from uuid import UUID


class PlatformAccess(Protocol):
    async def roles(self, user_id: UUID) -> list[str]: ...

    async def can_support(self, user_id: UUID) -> bool: ...
