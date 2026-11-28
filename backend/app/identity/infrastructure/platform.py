from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.organizations.infrastructure.tables import platform_roles, role_permissions


class SqlPlatformAccess:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def roles(self, user_id: UUID) -> list[str]:
        return list(
            await self._session.scalars(
                select(platform_roles.c.role_code).where(
                    platform_roles.c.user_id == user_id,
                )
            )
        )

    async def can_support(self, user_id: UUID) -> bool:
        return (
            await self._session.scalar(
                select(platform_roles.c.user_id)
                .join(
                    role_permissions,
                    role_permissions.c.role_code == platform_roles.c.role_code,
                )
                .where(
                    platform_roles.c.user_id == user_id,
                    role_permissions.c.permission_code == "platform.support",
                )
                .limit(1)
            )
        ) is not None
