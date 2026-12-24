"""The single error shape every endpoint returns (see docs/coding-standards.md)."""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from app.core.logging import request_id_var


class AppError(Exception):
    """An expected failure. Each subclass sets a stable code and a message that is safe to show."""

    status: int
    code: str
    message: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


def error_response(
    status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    detail = ErrorDetail(code=code, message=message, request_id=request_id_var.get() or "")
    return JSONResponse(ErrorResponse(error=detail).model_dump(), status, headers)


def internal_error_response() -> JSONResponse:
    return error_response(500, "internal_error", "Something went wrong. Please try again.")


def _handle_app_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, AppError)  # noqa: S101  # narrows the type; see registration
    return error_response(error.status, error.code, error.message)


def _handle_http_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # noqa: S101  # narrows the type; see registration
    status = HTTPStatus(error.status_code)
    # Built from the status, not error.detail, which may hold text not meant for users.
    return error_response(
        status, status.name.lower(), f"{status.phrase}.", dict(error.headers or {})
    )


def _handle_invalid_request(request: Request, error: Exception) -> JSONResponse:
    return error_response(422, "invalid_request", "Some of the information sent is not valid.")


def register_error_handlers(app: FastAPI) -> None:
    """Unexpected errors are not handled here but in RequestContextMiddleware."""
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(HTTPException, _handle_http_error)
    app.add_exception_handler(RequestValidationError, _handle_invalid_request)
