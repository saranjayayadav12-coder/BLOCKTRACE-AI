"""Environment-validated configuration using Pydantic v2 Settings.

Security rules:
- Never hardcode production secrets or API keys.
- Never define fields for cryptocurrency private keys or seed phrases.
- Never log secret values or connection strings containing credentials.
- Fail fast in production if required security/persistence settings are unsafe.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "BLOCKTRACE AI"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "0.1.0"
    app_debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    api_base_url: str = "http://127.0.0.1:8000"
    cors_allowed_origins: str = "http://localhost:3000"

    # Security & opaque server-side sessions
    secret_key: SecretStr = SecretStr("")
    session_cookie_name: str = "bt_session"
    csrf_cookie_name: str = "bt_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    session_ttl_minutes: int = Field(default=480, ge=5, le=10080)
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    login_rate_limit_attempts: int = Field(default=10, ge=1, le=200)
    login_rate_limit_window_seconds: int = Field(default=300, ge=10, le=3600)

    # PostgreSQL (async SQLAlchemy 2.x + psycopg3)
    database_url: SecretStr | None = None
    database_pool_size: int = Field(default=5, ge=1, le=100)
    database_max_overflow: int = Field(default=10, ge=0, le=200)
    database_pool_timeout: int = Field(default=30, ge=1, le=300)

    # Redis (optional for local development)
    redis_enabled: bool = False
    redis_url: SecretStr | None = None
    redis_connect_timeout: float = Field(default=5.0, gt=0.1, le=60.0)

    # S3-compatible object storage (MinIO locally)
    s3_enabled: bool = False
    s3_endpoint: str | None = None
    s3_access_key: SecretStr | None = None
    s3_secret_key: SecretStr | None = None
    s3_bucket: str = "blocktrace-evidence"
    s3_region: str = "us-east-1"
    s3_secure: bool = False

    # External blockchain providers (optional, explicit enablement, no hardcoded keys)
    blockchain_request_timeout_seconds: float = Field(default=10.0, gt=0.5, le=60.0)
    blockchain_max_retries: int = Field(default=2, ge=0, le=5)
    blockchain_max_response_bytes: int = Field(default=2_097_152, ge=1024, le=10_485_760)
    blockstream_enabled: bool = True
    blockstream_api_base_url: str = "https://blockstream.info/api"
    alchemy_enabled: bool = True
    alchemy_api_key: SecretStr | None = None
    etherscan_api_key: SecretStr | None = None
    blockchair_api_key: SecretStr | None = None

    llm_provider: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly."""
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url and self.database_url.get_secret_value().strip())

    @property
    def redis_configured(self) -> bool:
        return bool(
            self.redis_enabled and self.redis_url and self.redis_url.get_secret_value().strip()
        )

    @property
    def s3_configured(self) -> bool:
        return bool(
            self.s3_enabled
            and self.s3_endpoint
            and self.s3_access_key
            and self.s3_access_key.get_secret_value().strip()
            and self.s3_secret_key
            and self.s3_secret_key.get_secret_value().strip()
            and self.s3_bucket.strip()
        )

    @model_validator(mode="after")
    def validate_runtime_safety(self) -> "Settings":
        """Enforce stricter security checks and reject wildcard CORS in production."""
        if self.app_env == "production":
            if self.app_debug:
                raise ValueError("APP_DEBUG must be false in production.")
            secret_value = self.secret_key.get_secret_value()
            if not secret_value or len(secret_value) < 32 or "replace-with" in secret_value:
                raise ValueError(
                    "SECRET_KEY must be a strong random value (>=32 chars) in production."
                )
            if not self.database_configured:
                raise ValueError("DATABASE_URL is required in production.")
            if "*" in self.cors_origins_list:
                raise ValueError("Wildcard CORS origins are forbidden in production.")
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be true in production.")
            if self.s3_enabled and not self.s3_secure:
                raise ValueError("S3_SECURE must be true in production.")
        if self.session_cookie_samesite == "none" and not self.session_cookie_secure:
            raise ValueError("SameSite=None requires SESSION_COOKIE_SECURE=true.")
        if "*" in self.cors_origins_list:
            raise ValueError("Wildcard CORS origins cannot be used with credentialed sessions.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    return Settings()
