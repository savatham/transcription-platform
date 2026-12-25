"""Alembic environment: connects with the application settings and runs migrations."""

import logging

from alembic import context
from sqlalchemy import Connection, create_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.base import Base
from app.modules.accounts import models as accounts_models  # noqa: F401
from app.modules.media import models as media_models  # noqa: F401

# Import every module's models here so autogenerate and `alembic check` can see their tables.
target_metadata = Base.metadata


def run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline mode (--sql) is not supported.")

# Tests pass their own connection so they never touch the configured database.
provided_connection = context.config.attributes.get("connection")
if provided_connection is not None:
    run_migrations(provided_connection)
else:
    logging.basicConfig(format="%(levelname)s %(message)s")
    logging.getLogger("alembic").setLevel(logging.INFO)
    engine = create_engine(get_settings().database_url, poolclass=NullPool)
    with engine.connect() as migration_connection:
        run_migrations(migration_connection)
