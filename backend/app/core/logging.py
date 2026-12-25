"""One JSON object per log line, each carrying the ID of the request it belongs to."""

import json
import logging
import sys
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime

import psycopg
from fastapi.exceptions import ValidationException
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

REQUEST_LOGGER = "app.request"

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# The messages of these errors quote the rejected data, which may be personal or a transcript.
_ERRORS_QUOTING_DATA = (ValidationError, ValidationException, SQLAlchemyError)


def describe_exception(error: BaseException) -> str:
    """Format an error and what caused it, leaving out messages that could quote user data."""
    chain: list[BaseException] = []
    current: BaseException | None = error
    while current is not None and current not in chain:
        chain.append(current)
        hidden = current.__suppress_context__
        current = current.__cause__ or (None if hidden else current.__context__)
    return "\nwhich led to:\n".join(_describe_one(item) for item in reversed(chain))


def _safe_message(error: BaseException) -> str:
    if isinstance(error, psycopg.OperationalError) and error.sqlstate is None:
        return str(error)  # Could not connect: names the server and the reason, never row data.
    if isinstance(error, psycopg.Error):
        table, constraint = error.diag.table_name, error.diag.constraint_name
        return f"(message hidden) sqlstate={error.sqlstate} table={table} constraint={constraint}"
    if isinstance(error, _ERRORS_QUOTING_DATA):
        return "(message hidden)"
    return str(error)


def _describe_one(error: BaseException) -> str:
    name = f"{type(error).__module__}.{type(error).__qualname__}"
    lines = [*traceback.format_tb(error.__traceback__), f"{name}: {_safe_message(error)}"]
    if isinstance(error, BaseExceptionGroup):
        lines += [f"\ncontains:\n{describe_exception(item)}" for item in error.exceptions]
    return "".join(lines)


class JsonFormatter(logging.Formatter):
    """Extra values are passed as `extra={"context": {...}}`."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
            **getattr(record, "context", {}),
        }
        if record.exc_info and record.exc_info[1]:
            entry["error"] = describe_exception(record.exc_info[1])
        return json.dumps(entry, default=str)


class _AppHandler(logging.StreamHandler):  # type: ignore[type-arg]  # not generic at runtime
    """Marks our own handler, so configuring twice does not duplicate lines."""


def configure_logging(level: str) -> None:
    root = logging.getLogger()
    for handler in [h for h in root.handlers if isinstance(h, _AppHandler)]:
        root.removeHandler(handler)
    handler = _AppHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level)
    # Requests are always recorded, also when the level hides other information.
    logging.getLogger(REQUEST_LOGGER).setLevel(logging.INFO)

    # At DEBUG these write down storage addresses, which contain user IDs.
    for name in ("boto3", "botocore", "urllib3"):
        logging.getLogger(name).setLevel(logging.INFO)

    # Uvicorn installs its own plain-text handlers before it loads the app.
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # Its access log includes query strings; RequestContextMiddleware logs requests instead.
    logging.getLogger("uvicorn.access").disabled = True
