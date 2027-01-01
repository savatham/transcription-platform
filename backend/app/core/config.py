"""Application settings. All configuration comes from environment variables."""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

# The password docker-compose.yml and .env.example use for local development.
LOCAL_PASSWORD = "local-dev-only"  # noqa: S105

FileType = Literal["mp3", "wav", "m4a", "flac", "ogg", "mp4", "mov", "webm"]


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

    # An S3 service accepts at most 5 GB in one piece.
    max_upload_bytes: int = Field(default=2 * 1024**3, ge=1, le=5 * 1024**3)
    # A longer one needs higher limits for its text too: see modules/transcripts/editing.py.
    max_audio_duration_seconds: int = Field(default=2 * 60 * 60, ge=1, le=4 * 60 * 60)
    # Written as a list with commas: mp3,wav
    allowed_file_types: Annotated[list[FileType], NoDecode, Field(min_length=1)] = [
        "mp3",
        "wav",
        "m4a",
        "flac",
        "ogg",
        "mp4",
        "mov",
        "webm",
    ]

    # The speech-to-text engine. The fake one is free and makes up the text.
    asr_provider: Literal["fake", "deepgram"] = "fake"
    deepgram_api_key: SecretStr = SecretStr("")
    deepgram_model: str = "nova-3"
    deepgram_language: str = "en"
    # Deepgram also has addresses that keep the data in one region.
    deepgram_url: str = Field(default="https://api.deepgram.com", pattern="^https://")

    # Minutes that every account gets once.
    free_trial_minutes: int = Field(default=10, ge=0)
    # What the whole site may transcribe in one day (UTC), so that visitors cannot run up a bill.
    daily_transcription_minutes: int = Field(default=300, ge=0)
    # Lets users add minutes without paying, for trying the app.
    test_payments: bool = False
    # What one account can add that way in one day (UTC).
    daily_test_minutes: int = Field(default=120, ge=0)

    # How often one account can share a file with someone, so that nobody can flood or probe others.
    invitations_per_hour: int = Field(default=20, ge=1)

    # Any S3-compatible storage. Blank addresses mean Amazon S3 itself, and blank keys mean the
    # identity of the machine the app runs on.
    s3_endpoint_url: str = "http://127.0.0.1:8333"
    # The storage's address as browsers see it, if it differs from the one above.
    s3_public_url: str = ""
    s3_region: str = "us-east-1"
    s3_bucket: str = "media"
    s3_access_key_id: str = LOCAL_PASSWORD
    s3_secret_access_key: SecretStr = SecretStr(LOCAL_PASSWORD)

    @field_validator("allowed_file_types", mode="before")
    @classmethod
    def split_at_commas(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return [part.strip().lower() for part in value.split(",") if part.strip()]

    @model_validator(mode="after")
    def require_safe_storage(self) -> Self:
        key, secret = self.s3_access_key_id, self.s3_secret_access_key.get_secret_value()
        if bool(key) != bool(secret):
            raise ValueError("Set both S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY, or neither")
        if self.environment == "local":
            return self
        if LOCAL_PASSWORD in (key, secret):
            raise ValueError("S3_SECRET_ACCESS_KEY and S3_ACCESS_KEY_ID must not be the samples")
        for name in ("s3_endpoint_url", "s3_public_url"):
            address = getattr(self, name)
            if address and not address.startswith("https://"):
                raise ValueError(f"{name.upper()} must be blank or start with https://")
        return self

    @model_validator(mode="after")
    def require_real_password_when_deployed(self) -> Self:
        password = self.postgres_password.get_secret_value().strip()
        if self.environment != "local" and password in ("", LOCAL_PASSWORD):
            raise ValueError("POSTGRES_PASSWORD must be set to a real password outside local use")
        return self

    @model_validator(mode="after")
    def require_encrypted_email(self) -> Self:
        if self.smtp_security == "none" and (self.environment != "local" or self.smtp_username):
            raise ValueError(
                "SMTP_SECURITY must be starttls or tls outside local use, or with SMTP_USERNAME"
            )
        return self

    @model_validator(mode="after")
    def require_real_transcripts_when_deployed(self) -> Self:
        if self.environment != "local" and self.asr_provider == "fake":
            raise ValueError("ASR_PROVIDER must not be fake outside local use")
        if self.asr_provider == "deepgram" and not self.deepgram_api_key.get_secret_value().strip():
            raise ValueError("ASR_PROVIDER=deepgram needs DEEPGRAM_API_KEY")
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
