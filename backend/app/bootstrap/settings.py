"""Environment configuration at the application boundary."""

import ssl
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

import jwt
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PEIN_",
        env_file=(
            Path(__file__).resolve().parents[3] / "infra" / ".env.local",
            Path(__file__).resolve().parents[3] / ".env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    service_name: str = "Pein API"
    environment: Literal["development", "test", "production"] = "development"
    infrastructure_enabled: bool = True
    database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None
    worker_database_url: SecretStr | None = None
    redis_url: SecretStr | None = None
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    dependency_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    rate_http_per_minute: int = Field(default=600, ge=1, le=100_000)
    rate_identity_per_minute: int = Field(default=300, ge=1, le=100_000)
    rate_socket_connects_per_minute: int = Field(default=30, ge=1, le=10_000)
    rate_socket_messages_per_minute: int = Field(default=240, ge=1, le=100_000)
    telemetry_persistence_enabled: bool = True
    telemetry_buffer_capacity: int = Field(default=256, ge=16, le=4096)
    llm_provider: Literal["fake", "compatible"] = "fake"
    llm_base_url: str | None = None
    llm_model: str | None = Field(default=None, min_length=1, max_length=200)
    llm_api_key: SecretStr | None = None
    llm_timeout_seconds: float = Field(default=15, ge=1, le=60)
    llm_max_retries: int = Field(default=1, ge=0, le=2)
    llm_concurrency: int = Field(default=4, ge=1, le=32)
    llm_max_output_tokens: int = Field(default=500, ge=100, le=2000)
    llm_token_parameter: Literal["max_tokens", "max_completion_tokens"] = "max_tokens"
    stt_provider: Literal["fake", "compatible"] = "fake"
    tts_provider: Literal["fake", "compatible"] = "fake"
    stt_base_url: str | None = None
    tts_base_url: str | None = None
    stt_model: str | None = Field(default=None, min_length=1, max_length=200)
    stt_whisper_pcm_fast_path: bool = False
    tts_model: str | None = Field(default=None, min_length=1, max_length=200)
    stt_api_key: SecretStr | None = None
    tts_api_key: SecretStr | None = None
    tts_voice: str = Field(
        default="default", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$"
    )
    voice_timeout_seconds: float = Field(default=20, ge=1, le=25)
    voice_concurrency: int = Field(default=4, ge=1, le=16)
    realtime_voice_organizations: tuple[UUID, ...] = ()
    voice_embeddings_base_url: str | None = None
    voice_embeddings_model: str | None = Field(default=None, min_length=1, max_length=200)
    provider_ca_file: Path | None = None

    def provider_tls(self) -> ssl.SSLContext | bool:
        if self.provider_ca_file is None:
            return True
        context = ssl.create_default_context()
        context.load_verify_locations(cafile=str(self.provider_ca_file))
        return context

    @field_validator(
        "llm_base_url",
        "llm_model",
        "llm_api_key",
        "stt_base_url",
        "tts_base_url",
        "stt_model",
        "tts_model",
        "stt_api_key",
        "tts_api_key",
        "voice_embeddings_base_url",
        "voice_embeddings_model",
        mode="before",
    )
    @classmethod
    def empty_optional_llm_value(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("llm_base_url", "stt_base_url", "tts_base_url", "voice_embeddings_base_url")
    @classmethod
    def validate_llm_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or (
                parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            )
        ):
            raise ValueError("LLM endpoint requires HTTPS, except on localhost; no URL credentials")
        return value.rstrip("/")

    @model_validator(mode="after")
    def require_llm_configuration(self) -> Self:
        if self.environment == "production":
            if not self.infrastructure_enabled or self.redis_url is None:
                raise ValueError("Production security limits require shared Redis")
            if not self.cors_origins or any(
                urlsplit(origin).scheme != "https" for origin in self.cors_origins
            ):
                raise ValueError("Production requires explicit HTTPS CORS origins")
            if self.supabase_url and urlsplit(self.supabase_url).scheme != "https":
                raise ValueError("Production Auth requires HTTPS")
        if self.llm_provider == "compatible" and (
            not self.llm_base_url or not self.llm_model or not self.llm_model.strip()
        ):
            raise ValueError("Compatible LLM requires an explicit base URL and model")
        if self.stt_provider == "compatible" and (
            not self.stt_base_url or not self.stt_model or not self.stt_model.strip()
        ):
            raise ValueError("Compatible STT requires an explicit base URL and model")
        if self.tts_provider == "compatible" and (
            not self.tts_base_url or not self.tts_model or not self.tts_model.strip()
        ):
            raise ValueError("Compatible TTS requires an explicit base URL and model")
        if bool(self.voice_embeddings_base_url) != bool(
            self.voice_embeddings_model and self.voice_embeddings_model.strip()
        ):
            raise ValueError("Live voice embeddings require an explicit base URL and model")
        return self

    @field_validator("supabase_publishable_key")
    @classmethod
    def public_auth_key_only(cls, value: str | None) -> str | None:
        if value is None or value.startswith("sb_publishable_"):
            return value
        try:
            if jwt.decode(value, options={"verify_signature": False}).get("role") == "anon":
                return value
        except jwt.PyJWTError:
            pass
        raise ValueError("Only a Supabase publishable or legacy anon key may be exposed")

    @field_validator("supabase_url")
    @classmethod
    def validate_auth_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
            or (parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "localhost"})
        ):
            raise ValueError("Supabase requires HTTPS, except on localhost")
        return value.rstrip("/")

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or "*" in origin
            ):
                raise ValueError("CORS origins must be explicit HTTP(S) origins without paths")
        return origins
