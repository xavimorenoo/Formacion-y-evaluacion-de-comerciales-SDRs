import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.shared.health.bounded_probe import BoundedProbe
from app.shared.health.readiness import DependencyStatus


async def test_dependency_errors_are_safe_and_leave_the_process_alive(settings: Settings) -> None:
    class BrokenProbe:
        async def check(self) -> DependencyStatus:
            raise RuntimeError("postgresql://private:do-not-expose@example/database")

    app = create_app(settings, probes=(BoundedProbe("postgresql", BrokenProbe(), 0.1),))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/ready")
        assert response.status_code == 503
        assert "do-not-expose" not in response.text
        assert response.json()["checks"][-1] == {"name": "postgresql", "ready": False}
        assert (await client.get("/health")).status_code == 200


async def test_stalled_probe_has_a_deadline_and_can_recover() -> None:
    class RecoverableProbe:
        def __init__(self) -> None:
            self.available = asyncio.Event()

        async def check(self) -> DependencyStatus:
            await self.available.wait()
            return DependencyStatus("redis", True)

    dependency = RecoverableProbe()
    probe = BoundedProbe("redis", dependency, 0.01)
    assert (await probe.check()).ready is False
    dependency.available.set()
    assert (await probe.check()).ready is True


async def test_caller_cancellation_is_not_swallowed() -> None:
    class CancelledProbe:
        async def check(self) -> DependencyStatus:
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await BoundedProbe("redis", CancelledProbe(), 1).check()


async def test_missing_infrastructure_configuration_does_not_report_ready() -> None:
    settings = Settings(_env_file=None, database_url=None, redis_url=None)
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/ready")
        assert response.status_code == 503
        assert response.json()["checks"][1:] == [
            {"name": "postgresql", "ready": False},
            {"name": "redis", "ready": False},
        ]
