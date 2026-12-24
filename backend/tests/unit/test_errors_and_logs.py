import json
import logging
import sys
from collections.abc import Iterator

import psycopg
import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from starlette.requests import ClientDisconnect

from app.core.config import get_settings
from app.core.logging import JsonFormatter, configure_logging
from app.db.session import get_engine
from app.main import create_app

PRIVATE_TEXT = "patient-jane-doe"


class Note(BaseModel):
    number: int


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

    @app.get("/breaks-midway")
    def breaks_midway() -> StreamingResponse:
        def parts() -> Iterator[str]:
            yield "first part"
            raise RuntimeError("disk failed")

        return StreamingResponse(parts())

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


def test_a_response_that_breaks_midway_never_looks_complete(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = TestClient(app_with_failing_routes())

    with pytest.raises(RuntimeError, match="disk failed"):
        client.get("/breaks-midway")

    messages = [line["message"] for line in app_logs(capsys)]
    assert messages == ["Unhandled error", "Request finished"]


def test_a_client_that_leaves_is_not_logged_as_a_crash(capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app()

    @app.post("/upload")
    async def upload(request: Request) -> None:
        raise ClientDisconnect

    TestClient(app, raise_server_exceptions=False).post("/upload")

    logs = app_logs(capsys)
    assert [line["message"] for line in logs] == ["Client disconnected", "Request finished"]
    assert {line["level"] for line in logs} == {"INFO"}


def test_requests_are_logged_at_every_level(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    get_settings.cache_clear()

    TestClient(create_app()).get("/api/v1/health")

    assert [line["message"] for line in app_logs(capsys)] == ["Request finished"]


def test_the_web_server_logs_json_and_no_query_strings(capsys: pytest.CaptureFixture[str]) -> None:
    for name in ("uvicorn", "uvicorn.access"):
        logging.getLogger(name).addHandler(logging.StreamHandler(sys.stdout))

    configure_logging("INFO")
    logging.getLogger("uvicorn.error").info("Started")
    logging.getLogger("uvicorn.access").info("GET /?token=%s", PRIVATE_TEXT)

    [line] = capsys.readouterr().out.splitlines()
    assert json.loads(line)["message"] == "Started"


def formatted(error: Exception) -> str:
    record = logging.LogRecord("app", logging.ERROR, "", 0, "x", None, (type(error), error, None))
    return JsonFormatter().format(record)


def test_text_that_cannot_be_encoded_is_still_logged() -> None:
    assert formatted(RuntimeError("bad \ud800 name")).encode("utf-8")


def test_a_failed_database_connection_is_explained() -> None:
    assert "connection refused" in formatted(psycopg.OperationalError("connection refused"))


def test_sql_errors_do_not_quote_their_parameters() -> None:
    assert get_engine().hide_parameters
