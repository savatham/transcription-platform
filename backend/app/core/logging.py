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

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# The messages of these errors quote the rejected data, which may be personal or a transcript.
_ERRORS_QUOTING_DATA = (ValidationError, ValidationException, SQLAlchemyError, psycopg.Error)


def describe_exception(error: BaseException) -> str:
    """Format an error and what caused it, leaving out messages that could quote user data."""
    chain: list[BaseException] = []
    current: BaseException | None = error
    while current is not None and current not in chain:
        chain.append(current)
        hidden = current.__suppress_context__
        current = current.__cause__ or (None if hidden else current.__context__)
    return "\nwhich led to:\n".join(_describe_one(item) for item in reversed(chain))


def _describe_one(error: BaseException) -> str:
    name = f"{type(error).__module__}.{type(error).__qualname__}"
    message = "(message hidden)" if isinstance(error, _ERRORS_QUOTING_DATA) else str(error)
    lines = [*traceback.format_tb(error.__traceback__), f"{name}: {message}"]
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
        return json.dumps(entry, ensure_ascii=False, default=str)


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

    # Uvicorn installs its own plain-text handlers before it loads the app.
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # Its access log includes query strings; RequestContextMiddleware logs requests instead.
    logging.getLogger("uvicorn.access").disabled = True
