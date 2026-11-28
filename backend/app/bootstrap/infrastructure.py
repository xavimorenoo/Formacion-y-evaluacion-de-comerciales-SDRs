"""Select and own database/Redis resources for one application instance."""

import httpx
from redis.asyncio import Redis

from app.bootstrap.settings import Settings
from app.identity.infrastructure.supabase_identity import SupabaseIdentityProvider
from app.shared.health.bounded_probe import BoundedProbe
from app.shared.health.database_probe import DatabaseProbe
from app.shared.health.readiness import ReadinessProbe
from app.shared.health.redis_probe import RedisProbe
from app.shared.persistence.database import Database
from app.shared.telemetry.metrics import Metrics


class Infrastructure:
    def __init__(self, settings: Settings, metrics: Metrics | None = None) -> None:
        self.http = httpx.AsyncClient(timeout=settings.dependency_timeout_seconds)
        self.identity = (
            SupabaseIdentityProvider(
                self.http,
                settings.supabase_url + "/auth/v1",
                settings.supabase_publishable_key,
            )
            if settings.supabase_url and settings.supabase_publishable_key
            else None
        )
        self.database = (
            Database(settings.database_url.get_secret_value(), metrics)
            if settings.database_url
            else None
        )
        self.redis: Redis | None = (
            Redis.from_url(
                settings.redis_url.get_secret_value(),
                socket_connect_timeout=settings.dependency_timeout_seconds,
                socket_timeout=settings.dependency_timeout_seconds,
                decode_responses=True,
            )
            if settings.redis_url
            else None
        )
        self.probes: tuple[ReadinessProbe, ...] = (
            BoundedProbe(
                "postgresql",
                DatabaseProbe(self.database.engine) if self.database else None,
                settings.dependency_timeout_seconds,
            ),
            BoundedProbe(
                "redis",
                RedisProbe(self.redis) if self.redis else None,
                settings.dependency_timeout_seconds,
            ),
        )

    async def close(self) -> None:
        await self.http.aclose()
        try:
            if self.redis is not None:
                await self.redis.aclose()
        finally:
            if self.database is not None:
                await self.database.close()
