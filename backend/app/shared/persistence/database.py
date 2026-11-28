"""A bounded async connection pool and a new session for each unit of work."""

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from app.shared.telemetry.metrics import Metrics, instrument_database


class Database:
    def __init__(self, url: str, metrics: Metrics | None = None) -> None:
        if not url.startswith("postgresql+psycopg://"):
            raise ValueError("Database connections must use PostgreSQL with the psycopg driver")
        self.engine: AsyncEngine = create_async_engine(
            url,
            pool_size=5,
            max_overflow=5,
            pool_timeout=3,
            pool_pre_ping=True,
            hide_parameters=True,
            connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
        )
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        if metrics is not None:
            instrument_database(self.engine.sync_engine, metrics)

    async def close(self) -> None:
        await self.engine.dispose()
