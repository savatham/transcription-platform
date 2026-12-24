import json
import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from app.main import create_app

PRIVATE_TEXT = "patient-jane-doe"


class Note(BaseModel):
    number: int


@pytest.fixture(autouse=True)
def restore_log_handlers() -> Iterator[None]:
    handlers = logging.getLogger().handlers[:]
    yield
    logging.getLogger().handlers[:] = handlers


def app_with_failing_routes() -> FastAPI:
    """Call inside the test: `capsys` reads a different stream while fixtures are set up."""
    app = create_app()

    @app.post("/notes")
    def create_note(note: Note) -> None: ...

    @app.get("/refused")
    def refused() -> None:
        raise HTTPException(403, detail=PRIVATE_TEXT)

    @app.get("/crash")
    def crash() -> None:
        raise RuntimeError("storage bucket is missing")

    @app.get("/database-crash")
    def database_crash() -> None:
        raise IntegrityError(
            "INSERT", {}, Exception(f"Key (email)=({PRIVATE_TEXT}) exists")
        ) from None

    @app.get("/bad-output", response_model=Note)
    def bad_output() -> dict[str, str]:
        return {"number": PRIVATE_TEXT}

    return app


def app_logs(capsys: pytest.CaptureFixture[str]) -> list[dict[str, object]]:
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    return [line for line in lines if str(line["logger"]).startswith("app.")]


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/api/v1/unknown", 404, "not_found"),
        ("DELETE", "/api/v1/health", 405, "method_not_allowed"),
        ("POST", "/notes", 422, "invalid_request"),
        ("GET", "/refused", 403, "forbidden"),
        ("GET", "/crash", 500, "internal_error"),
        ("GET", "/database-crash", 500, "internal_error"),
        ("GET", "/bad-output", 500, "internal_error"),
    ],
)
def test_every_error_is_safe_and_traceable(
    capsys: pytest.CaptureFixture[str],
    method: str,
    path: str,
    status: int,
    code: str,
) -> None:
    body = {"number": PRIVATE_TEXT} if method == "POST" else None

    response = TestClient(app_with_failing_routes()).request(
        method, f"{path}?token={PRIVATE_TEXT}", json=body
    )

    logs = app_logs(capsys)
    error = response.json()["error"]
    assert response.status_code == status
    assert response.json().keys() == {"error"}
    assert error.keys() == {"code", "message", "request_id"}
    assert error["code"] == code
    assert error["request_id"] == response.headers["X-Request-ID"]
    assert PRIVATE_TEXT not in response.text
    assert "bucket" not in response.text

    finished = [line for line in logs if line["message"] == "Request finished"]
    assert len(finished) == 1
    assert finished[0].items() >= {"method": method, "path": path, "status": status}.items()
    assert isinstance(finished[0]["duration_ms"], float)
    assert {line["request_id"] for line in logs} == {error["request_id"]}
    assert PRIVATE_TEXT not in json.dumps(logs)


def test_the_log_explains_a_crash(capsys: pytest.CaptureFixture[str]) -> None:
    TestClient(app_with_failing_routes()).get("/crash")

    [crash] = [line for line in app_logs(capsys) if line["level"] == "ERROR"]
    assert "RuntimeError: storage bucket is missing" in str(crash["error"])
    assert "in crash" in str(crash["error"])


def test_request_ids_are_unique_and_never_taken_from_the_client() -> None:
    client = TestClient(app_with_failing_routes())

    ids = {
        client.get("/api/v1/health", headers={"X-Request-ID": "forged"}).headers["X-Request-ID"]
        for _ in range(2)
    }

    assert len(ids) == 2
    assert "forged" not in ids
