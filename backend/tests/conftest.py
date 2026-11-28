import asyncio
import sys
from collections.abc import AsyncIterator, Callable

import pytest
from httpx import ASGITransport, AsyncClient

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings


@pytest.fixture(autouse=True)
def fake_provider_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # Local provider configuration must never turn an ordinary test into a paid request.
    monkeypatch.setenv("PEIN_LLM_PROVIDER", "fake")
    monkeypatch.setenv("PEIN_STT_PROVIDER", "fake")
    monkeypatch.setenv("PEIN_TTS_PROVIDER", "fake")
    monkeypatch.setenv("PEIN_ENVIRONMENT", "test")
    # Keep legacy integration traffic out of developer quotas. Dedicated security
    # tests set explicit small budgets and exercise both memory and real Redis.
    monkeypatch.setenv("PEIN_RATE_HTTP_PER_MINUTE", "10000")
    monkeypatch.setenv("PEIN_RATE_IDENTITY_PER_MINUTE", "10000")


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        service_name="Pein test API",
        infrastructure_enabled=False,
    )


def pytest_asyncio_loop_factories() -> dict[str, Callable[[], asyncio.AbstractEventLoop]]:
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else asyncio.new_event_loop
    return {"platform": factory}


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client
