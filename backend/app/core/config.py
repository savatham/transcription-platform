"""Application settings. All configuration comes from environment variables."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

# The password docker-compose.yml and .env.example use for local development.
LOCAL_DATABASE_PASSWORD = "local-dev-only"  # noqa: S105


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        # Startup errors name the setting but must never print its value.
        hide_input_in_errors=True,
    )

    app_name: str = "transcription-platform"
    environment: Literal["local", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_user: str = "app"
    postgres_password: SecretStr = SecretStr("")
    postgres_db: str = "transcription"

    @model_validator(mode="after")
    def require_real_password_when_deployed(self) -> Self:
        password = self.postgres_password.get_secret_value().strip()
        if self.environment != "local" and password in ("", LOCAL_DATABASE_PASSWORD):
            raise ValueError("POSTGRES_PASSWORD must be set to a real password outside local use")
        return self

    @property
    def database_url(self) -> URL:
        """Built from parts so special characters in the password need no escaping."""
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
