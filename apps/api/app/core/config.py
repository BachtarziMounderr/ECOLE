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
        default=PostgresDsn("postgresql+asyncpg://lingua_app:lingua_app@localhost:55432/lingua")
    )
    # Owner role used by Alembic only (the app role has no DDL rights and no BYPASSRLS).
    migration_database_url: str = (
        "postgresql+asyncpg://lingua_owner:lingua_owner@localhost:55432/lingua"
    )
    redis_url: RedisDsn = Field(default=RedisDsn("redis://localhost:6379/0"))

    jwt_secret: SecretStr = SecretStr("dev-only-jwt-secret-change-me-in-env-0123456789")
    access_token_ttl_seconds: int = 15 * 60
    refresh_token_ttl_seconds: int = 30 * 24 * 3600
    mfa_pending_ttl_seconds: int = 5 * 60
    # Fernet key used to encrypt TOTP secrets at rest. Empty = derived from jwt_secret (dev only).
    field_encryption_key: SecretStr = SecretStr("")
    cookie_secure: bool = True

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_use_tls: bool = False
    mail_from: str = "Lingua AI <no-reply@lingua.local>"
    # "smtp" sends real mail (Mailpit in dev); "memory" keeps mail in-process (tests).
    email_backend: Literal["smtp", "memory"] = "smtp"

    storage_backend: Literal["s3", "memory"] = "s3"
    s3_endpoint_url: str = "http://localhost:8333"
    s3_public_endpoint_url: str = "http://localhost:8333"
    s3_access_key: str = "lingua-s3"
    s3_secret_key: SecretStr = SecretStr("")
    s3_bucket: str = "lingua"

    # "mock" (offline, free), "gemini", or "auto" (gemini when GEMINI_API_KEY is set).
    llm_provider: str = "mock"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = "gemini-3.6-flash"
    llm_fallback_provider: str = ""
    llm_api_key: SecretStr = SecretStr("")
    tts_provider: str = "browser"
    tts_api_key: SecretStr = SecretStr("")

    vapid_public_key: str = ""
    vapid_private_key: SecretStr = SecretStr("")
    vapid_subject: str = "mailto:admin@lingua.local"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
