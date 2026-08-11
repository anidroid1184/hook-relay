"""Application configuration via environment variables."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment or `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="hook-relay", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=False, alias="DEBUG")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")

    webhook_secret: SecretStr = Field(
        default=SecretStr("whsec_change_me_in_production"),
        alias="WEBHOOK_SECRET",
    )
    timestamp_tolerance_seconds: int = Field(
        default=300,
        alias="TIMESTAMP_TOLERANCE_SECONDS",
        ge=1,
    )

    database_url: str = Field(
        default="sqlite+aiosqlite:///./hook_relay.db",
        alias="DATABASE_URL",
    )

    downstream_url: str = Field(
        default="http://localhost:9000/webhook",
        alias="DOWNSTREAM_URL",
    )
    dispatch_interval_seconds: float = Field(
        default=2.0,
        alias="DISPATCH_INTERVAL_SECONDS",
        gt=0,
    )
    max_retry_attempts: int = Field(default=5, alias="MAX_RETRY_ATTEMPTS", ge=1)
    retry_base_delay_seconds: float = Field(
        default=1.0,
        alias="RETRY_BASE_DELAY_SECONDS",
        gt=0,
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
