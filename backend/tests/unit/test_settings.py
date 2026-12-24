from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture(autouse=True)
def fresh_settings() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("variables", "named"),
    [
        ({"ENVIRONMENT": "prodution"}, "environment"),
        ({"LOG_LEVEL": "loud"}, "log_level"),
        ({"POSTGRES_PORT": "99999"}, "postgres_port"),
        ({"ENVIRONMENT": "production", "POSTGRES_PASSWORD": ""}, "POSTGRES_PASSWORD"),
        ({"ENVIRONMENT": "staging", "POSTGRES_PASSWORD": "local-dev-only"}, "POSTGRES_PASSWORD"),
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

    assert create_app()
