"""Check the runtime database connection without disclosing connection details."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.shared.health.readiness import DependencyStatus


class DatabaseProbe:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def check(self) -> DependencyStatus:
        async with self._engine.connect() as connection:
            result = await connection.execute(text("SELECT 1"))
            return DependencyStatus("postgresql", result.scalar_one() == 1)
