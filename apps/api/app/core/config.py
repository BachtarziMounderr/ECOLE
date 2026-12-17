"""Application settings loaded from environment variables (never hard-code secrets)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    app_name: str = "Lingua AI"
    public_base_url: str = "http://localhost:8088"
    log_level: str = "INFO"

    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+asyncpg://lingua_app:lingua_app@localhost:5432/lingua")
    )
    # Owner role used by Alembic only (the app role has no DDL rights and no BYPASSRLS).
    migration_database_url: str = "postgresql+asyncpg://lingua_owner:lingua_owner@localhost:5432/lingua"
    redis_url: RedisDsn = Field(default=RedisDsn("redis://localhost:6379/0"))

    jwt_secret: SecretStr = SecretStr("change-me-in-env")
    access_token_ttl_seconds: int = 15 * 60
    refresh_token_ttl_seconds: int = 30 * 24 * 3600

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
