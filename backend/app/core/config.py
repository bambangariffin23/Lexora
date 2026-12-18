from pathlib import Path
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    app_name: str = "Lexora"
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://lexora:lexora_dev_pass@localhost:5432/lexora"
    test_database_url: str = "postgresql+psycopg://lexora:lexora_dev_pass@localhost:5432/lexora_test"
    secret_key: str = "replace-this-with-a-long-random-secret"

    session_cookie_name: str = "lexora_session"
    session_ttl_hours: int = 168
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    rate_limit_auth_max_attempts: int = 10
    rate_limit_auth_window_seconds: int = 60

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
