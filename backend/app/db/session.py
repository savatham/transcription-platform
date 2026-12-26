"""Database engine and per-request sessions."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings

CONNECT_TIMEOUT_SECONDS = 2

# Makes PostgreSQL notice within a minute that a client's machine is gone, and end what it held.
# The default is two hours, during which another worker could not take over its job.
_KEEPALIVE = " ".join(
    f"-c tcp_keepalives_{name}={value}"
    for name, value in (("idle", 30), ("interval", 10), ("count", 3))
)


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        # Keeps user data out of SQL error messages.
        hide_parameters=True,
        # Replaces connections that died while idle, for example after a database restart.
        pool_pre_ping=True,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS, "options": _KEEPALIVE},
    )


def get_session() -> Iterator[Session]:
    """FastAPI dependency. Services commit explicitly; anything uncommitted is rolled back."""
    with Session(get_engine()) as session:
        yield session
