import pytest
from pydantic import ValidationError

from app.main import create_app


@pytest.mark.parametrize(
    ("variables", "named"),
    [
        ({"ENVIRONMENT": "prodution"}, "environment"),
        ({"LOG_LEVEL": "loud"}, "log_level"),
        ({"POSTGRES_PORT": "99999"}, "postgres_port"),
        ({"ENVIRONMENT": "production", "POSTGRES_PASSWORD": ""}, "POSTGRES_PASSWORD"),
        ({"ENVIRONMENT": "staging", "POSTGRES_PASSWORD": "local-dev-only"}, "POSTGRES_PASSWORD"),
        (
            {
                "ENVIRONMENT": "production",
                "POSTGRES_PASSWORD": "a-real-password",
                "SMTP_SECURITY": "none",
            },
            "SMTP_SECURITY",
        ),
        ({"SMTP_USERNAME": "me", "SMTP_SECURITY": "none"}, "SMTP_SECURITY"),
    ],
)
def test_the_app_refuses_to_start_with_unsafe_settings(
    monkeypatch: pytest.MonkeyPatch, variables: dict[str, str], named: str
) -> None:
    for name, value in variables.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError) as error:
        create_app()

    assert named in str(error.value)
    assert "local-dev-only" not in str(error.value)
    assert "99999" not in str(error.value)


def test_the_app_starts_in_production_with_a_real_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("POSTGRES_PASSWORD", "a-real-password")
    monkeypatch.setenv("SMTP_SECURITY", "starttls")

    assert create_app()
