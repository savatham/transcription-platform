"""Gives every request an ID, logs it once, and turns crashes into a safe response."""

import logging
import time
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.requests import ClientDisconnect
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import internal_error_response
from app.core.logging import REQUEST_LOGGER, request_id_var

REQUEST_ID_HEADER = "X-Request-ID"

logger = logging.getLogger(REQUEST_LOGGER)


class RequestContextMiddleware:
    """Handles crashes itself: a FastAPI handler for `Exception` runs outside all middleware,
    where the request ID is already gone."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Always our own ID: one sent by the client could forge or confuse log entries.
        request_id = uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except ClientDisconnect:
            # Normal, for example a cancelled upload. Nobody is left to answer.
            logger.info("Client disconnected")
        except Exception:
            logger.exception("Unhandled error")
            if status is not None:
                raise  # Part of the response is already sent; the server must drop the connection.
            await internal_error_response()(scope, receive, send_with_id)
        finally:
            context = {
                "method": scope["method"],
                "path": scope["path"],
                "status": status,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            }
            logger.info("Request finished", extra={"context": context})
            request_id_var.reset(token)
