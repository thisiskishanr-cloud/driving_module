"""Runtime configuration. Every value can be overridden with an FG_* environment variable."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FG_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://firstgear:firstgear@localhost:5432/firstgear"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "dev-only-secret-change-me-in-production-please"
    jwt_algorithm: str = "HS256"
    jwt_ttl_minutes: int = 12 * 60
    bcrypt_rounds: int = 12

    cors_origins: list[str] = ["http://localhost:3000"]

    # Business display timezone. Storage is always UTC.
    display_timezone: str = "Asia/Kolkata"

    # Event backbone
    outbox_max_attempts: int = 5
    outbox_base_backoff_seconds: int = 5
    outbox_poll_seconds: float = 2.0

    # Login brute-force guard (Redis-backed)
    login_max_attempts: int = 10
    login_window_seconds: int = 300


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
