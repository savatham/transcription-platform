import socket
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.core.config import Settings, get_settings
from app.main import create_app


def client_with(settings: Settings) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


@pytest.fixture(params=["stopped", "hanging"])
def unavailable_database_port(request: pytest.FixtureRequest) -> Iterator[int]:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        if request.param == "hanging":
            server.listen()  # accepts the connection, then never answers
        yield server.getsockname()[1]


def test_ready_when_the_database_answers(empty_database: Engine) -> None:
    settings = get_settings().model_copy(update={"postgres_db": empty_database.url.database})

    response = client_with(settings).get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_not_ready_but_still_alive_when_the_database_is_unavailable(
    unavailable_database_port: int,
) -> None:
    client = client_with(
        Settings(postgres_host="127.0.0.1", postgres_port=unavailable_database_port)
    )

    started = time.monotonic()
    ready = client.get("/api/v1/health/ready")
    elapsed = time.monotonic() - started

    assert ready.status_code == 503
    assert ready.json() == {"status": "unavailable"}
    assert elapsed < 3.5
    assert client.get("/api/v1/health").status_code == 200
