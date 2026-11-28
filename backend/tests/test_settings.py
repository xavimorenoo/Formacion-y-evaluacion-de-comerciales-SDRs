import pytest
from pydantic import ValidationError

from app.bootstrap.settings import Settings


@pytest.mark.parametrize("origin", ["*", "https://*.example.com", "https://example.com/path"])
def test_cors_rejects_wildcards_and_paths(origin: str) -> None:
    with pytest.raises(ValidationError, match="explicit HTTP"):
        Settings(_env_file=None, cors_origins=(origin,))


def test_environment_settings_are_loaded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PEIN_SERVICE_NAME", "Configured Pein API")
    monkeypatch.setenv("PEIN_CORS_ORIGINS", '["https://training.example.com"]')
    settings = Settings(_env_file=None)
    assert settings.service_name == "Configured Pein API"
    assert settings.cors_origins == ("https://training.example.com",)


@pytest.mark.parametrize(
    "key", ["sb_secret_never-public", "not-a-key", "eyJyb2xlIjoic2VydmljZV9yb2xlIn0"]
)
def test_auth_configuration_rejects_secret_or_invalid_keys(key: str) -> None:
    with pytest.raises(ValidationError, match="publishable or legacy anon"):
        Settings(_env_file=None, supabase_publishable_key=key)


def test_auth_configuration_accepts_publishable_key() -> None:
    settings = Settings(
        _env_file=None,
        supabase_url="http://127.0.0.1:15421/",
        supabase_publishable_key="sb_publishable_test-only",
    )
    assert settings.supabase_url == "http://127.0.0.1:15421"


@pytest.mark.parametrize(
    "url",
    [
        "http://remote.invalid/v1",
        "https://user:secret@remote.invalid/v1",
        "https://remote.invalid/v1?key=secret",
        "https://remote.invalid/v1#fragment",
    ],
)
def test_llm_endpoint_rejects_unencrypted_remote_urls_and_credentials(url: str) -> None:
    with pytest.raises(ValidationError, match="HTTPS"):
        Settings(_env_file=None, llm_base_url=url)


def test_llm_default_is_fake_and_compatible_configuration_requires_a_model() -> None:
    assert Settings(_env_file=None).llm_provider == "fake"
    with pytest.raises(ValidationError, match="explicit base URL and model"):
        Settings(_env_file=None, llm_provider="compatible", llm_base_url="http://127.0.0.1:8080/v1")
    settings = Settings(
        _env_file=None,
        llm_provider="compatible",
        llm_base_url="http://127.0.0.1:8080/v1",
        llm_model="local-model",
    )
    assert settings.llm_api_key is None
