from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseServiceSettings(BaseSettings):
    """Base settings for every service, read from environment variables."""

    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    SERVICE_NAME: str
    API_PREFIX: str
    DATABASE_URL: str | None = None
    KAFKA_BOOTSTRAP_SERVERS: str | None = None
    LOG_LEVEL: str = "INFO"
    # If set, spans are sent via OTLP/gRPC to this address (e.g. http://jaeger:4317).
    OTEL_EXPORTER_OTLP_ENDPOINT: str | None = None

    @field_validator("API_PREFIX")
    @classmethod
    def _normalize_prefix(cls, value: str) -> str:
        return "/" + value.strip("/")

    @field_validator("DATABASE_URL")
    @classmethod
    def _use_asyncpg_driver(cls, value: str | None) -> str | None:
        if value is None:
            return None
        for scheme in ("postgres://", "postgresql://"):
            if value.startswith(scheme):
                return value.replace(scheme, "postgresql+asyncpg://", 1)
        return value
