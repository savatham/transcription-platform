import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app

# Accepted in production.
SAFE = {
    "ENVIRONMENT": "production",
    "POSTGRES_PASSWORD": "a-real-password",
    "SMTP_SECURITY": "starttls",
    "S3_ACCESS_KEY_ID": "a-real-id",
    "S3_SECRET_ACCESS_KEY": "a-real-key",
    "S3_ENDPOINT_URL": "",
    "S3_PUBLIC_URL": "",
}


@pytest.mark.parametrize(
    ("variables", "named"),
    [
        ({"ENVIRONMENT": "prodution"}, "environment"),
        ({"LOG_LEVEL": "loud"}, "log_level"),
        ({"POSTGRES_PORT": "99999"}, "postgres_port"),
        ({"POSTGRES_PASSWORD": ""}, "POSTGRES_PASSWORD"),
        ({"POSTGRES_PASSWORD": "local-dev-only"}, "POSTGRES_PASSWORD"),
        ({"SMTP_SECURITY": "none"}, "SMTP_SECURITY"),
        ({"ENVIRONMENT": "local", "SMTP_USERNAME": "me", "SMTP_SECURITY": "none"}, "SMTP_SECURITY"),
        ({"MAX_UPLOAD_BYTES": "0"}, "max_upload_bytes"),
        ({"MAX_AUDIO_DURATION_SECONDS": "0"}, "max_audio_duration_seconds"),
        ({"ALLOWED_FILE_TYPES": "mp3,exe"}, "allowed_file_types"),
        ({"ALLOWED_FILE_TYPES": ""}, "allowed_file_types"),
        ({"S3_SECRET_ACCESS_KEY": "local-dev-only"}, "S3_SECRET_ACCESS_KEY"),
        ({"S3_ACCESS_KEY_ID": "local-dev-only"}, "S3_ACCESS_KEY_ID"),
        ({"ENVIRONMENT": "local", "S3_SECRET_ACCESS_KEY": ""}, "S3_SECRET_ACCESS_KEY"),
        ({"S3_PUBLIC_URL": "http://files.example"}, "S3_PUBLIC_URL"),
        ({"S3_ENDPOINT_URL": "http://127.0.0.1:8333"}, "S3_ENDPOINT_URL"),
        ({"ASR_PROVIDER": "fake"}, "ASR_PROVIDER"),
    ],
)
def test_the_app_refuses_to_start_with_unsafe_settings(
    monkeypatch: pytest.MonkeyPatch, variables: dict[str, str], named: str
) -> None:
    for name, value in {**SAFE, **variables}.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError) as error:
        create_app()

    assert named in str(error.value)
    assert "local-dev-only" not in str(error.value)
    assert "99999" not in str(error.value)


def test_only_the_missing_real_engine_keeps_the_app_out_of_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in SAFE.items():
        monkeypatch.setenv(name, value)

    # Must become "it starts" with the first real engine (#27).
    with pytest.raises(ValidationError) as error:
        create_app()
    assert [problem["msg"] for problem in error.value.errors()] == [
        "Value error, ASR_PROVIDER must not be fake outside local use"
    ]


def test_file_types_are_written_with_commas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_FILE_TYPES", "MP3, wav")

    assert Settings().allowed_file_types == ["mp3", "wav"]
