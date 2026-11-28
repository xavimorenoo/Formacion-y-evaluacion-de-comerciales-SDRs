from typing import Protocol

from app.identity.domain.models import User, VerifiedIdentity


class IdentityProvider(Protocol):
    async def verify(self, token: str) -> VerifiedIdentity: ...


class UserRepository(Protocol):
    async def resolve(self, identity: VerifiedIdentity) -> User: ...

    async def update_name(self, user: User, display_name: str) -> User: ...
