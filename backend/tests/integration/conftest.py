"""Gives integration tests a real PostgreSQL database, created empty and dropped afterwards."""

from collections.abc import Iterator

import pytest
from sqlalchemy import URL, Engine, create_engine, text
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


def require_test_database(url: URL) -> str:
    """Return the database name, refusing any that is not clearly disposable."""
    if not url.database or not url.database.endswith("_test"):
        raise ValueError(f"Refusing to drop {url.database!r}: the name must end in '_test'.")
    return url.database


def _drop(admin: Engine, name: str) -> None:
    quoted = admin.dialect.identifier_preparer.quote(name)
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)"))


@pytest.fixture
def empty_database() -> Iterator[Engine]:
    configured = get_settings().database_url
    url = configured.set(database=f"{configured.database}_test")
    name = require_test_database(url)
    # CREATE and DROP DATABASE cannot run inside a transaction.
    admin = create_engine(configured, poolclass=NullPool, isolation_level="AUTOCOMMIT")

    _drop(admin, name)
    with admin.connect() as connection:
        quoted = admin.dialect.identifier_preparer.quote(name)
        connection.execute(text(f"CREATE DATABASE {quoted}"))

    engine = create_engine(url, poolclass=NullPool)
    yield engine
    _drop(admin, name)
