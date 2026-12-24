"""Undoes the process-wide changes that creating an app makes, so tests stay independent."""

import logging
from collections.abc import Iterator

import pytest

from app.core.config import get_settings
from app.core.logging import REQUEST_LOGGER
from app.db.session import get_engine

LOGGERS = ("", "uvicorn", "uvicorn.error", "uvicorn.access", REQUEST_LOGGER)


@pytest.fixture(autouse=True)
def isolated_settings_and_logging() -> Iterator[None]:
    loggers = [logging.getLogger(name) for name in LOGGERS]
    before = [(log, log.handlers[:], log.level, log.propagate, log.disabled) for log in loggers]
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()
    for log, handlers, level, propagate, disabled in before:
        log.handlers[:] = handlers
        log.setLevel(level)
        log.propagate = propagate
        log.disabled = disabled
