from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings
from app.shared.health.readiness import DependencyStatus


async def test_health_reports_a_live_process(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "Pein test API"}
    assert response.headers["cache-control"] == "no-store"
    assert UUID(response.headers["x-request-id"])


async def test_readiness_after_startup(client: AsyncClient) -> None:
    response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": [{"name": "application", "ready": True}],
    }
    assert response.headers["cache-control"] == "no-store"


async def test_readiness_fails_before_startup_and_after_shutdown(settings: Settings) -> None:
    app = create_app(settings)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/ready")).status_code == 503
        async with app.router.lifespan_context(app):
            assert (await client.get("/ready")).status_code == 200
        assert (await client.get("/ready")).status_code == 503


async def test_dependency_can_fail_without_killing_liveness(settings: Settings) -> None:
    class UnavailableProbe:
        async def check(self) -> DependencyStatus:
            return DependencyStatus(name="test_dependency", ready=False)

    app = create_app(settings, probes=(UnavailableProbe(),))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        assert (await client.get("/health")).status_code == 200
        response = await client.get("/ready")
        assert response.status_code == 503
        assert response.json()["status"] == "not_ready"
        assert response.json()["checks"][-1] == {"name": "test_dependency", "ready": False}


async def test_valid_request_id_is_preserved_and_invalid_id_replaced(client: AsyncClient) -> None:
    request_id = str(uuid4())
    response = await client.get("/health", headers={"X-Request-ID": request_id})
    assert response.headers["x-request-id"] == request_id
    response = await client.get("/health", headers={"X-Request-ID": "untrusted-client-text"})
    assert UUID(response.headers["x-request-id"])


async def test_cors_allows_only_configured_origins(client: AsyncClient) -> None:
    allowed = await client.get("/ready", headers={"Origin": "http://127.0.0.1:5173"})
    denied = await client.get("/ready", headers={"Origin": "https://untrusted.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert "access-control-allow-origin" not in denied.headers


async def test_openapi_describes_readiness_failure(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    assert "503" in response.json()["paths"]["/ready"]["get"]["responses"]
