"""Gives integration tests a real PostgreSQL database, created empty and dropped afterwards."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import URL, Engine, create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.integrations.email import Email, get_email_sender
from app.main import create_app

NewBrowser = Callable[..., TestClient]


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


@pytest.fixture
def database(empty_database: Engine) -> Engine:
    """A test database with all tables."""
    config = Config(Path(__file__).parents[2] / "alembic.ini")
    with empty_database.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    return empty_database


@pytest.fixture
def inbox() -> list[Email]:
    return []


@pytest.fixture
def new_browser(database: Engine, inbox: list[Email]) -> NewBrowser:
    """Each call returns a client with its own cookies, all sharing one database."""

    def open_browser(**settings: object) -> TestClient:
        def session() -> Iterator[Session]:
            with Session(database) as db:
                yield db

        app = create_app()
        app.dependency_overrides[get_session] = session
        app.dependency_overrides[get_email_sender] = lambda: inbox.append
        app.dependency_overrides[get_settings] = lambda: Settings().model_copy(update=settings)
        return TestClient(app)

    return open_browser
