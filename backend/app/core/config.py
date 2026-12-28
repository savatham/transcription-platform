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

    session_lifetime_days: int = Field(default=14, ge=1)
    # Wrong passwords allowed for one email address within the window.
    sign_in_attempt_limit: int = Field(default=10, ge=1)
    sign_in_attempt_window_minutes: int = Field(default=15, ge=1)

    # At most an hour, because older codes are deleted.
    email_code_lifetime_minutes: int = Field(default=15, ge=1, le=60)
    # Codes sent to one email address, so nobody can flood someone's inbox.
    email_codes_per_hour: int = Field(default=5, ge=1)

    # The defaults reach the local test inbox (Mailpit).
    smtp_host: str = "127.0.0.1"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_security: Literal["none", "starttls", "tls"] = "none"
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    email_from: str = "Transcription platform <no-reply@example.com>"

    @model_validator(mode="after")
    def require_real_password_when_deployed(self) -> Self:
        password = self.postgres_password.get_secret_value().strip()
        if self.environment != "local" and password in ("", LOCAL_DATABASE_PASSWORD):
            raise ValueError("POSTGRES_PASSWORD must be set to a real password outside local use")
        return self

    @model_validator(mode="after")
    def require_encrypted_email(self) -> Self:
        if self.smtp_security == "none" and (self.environment != "local" or self.smtp_username):
            raise ValueError(
                "SMTP_SECURITY must be starttls or tls outside local use, or with SMTP_USERNAME"
            )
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
