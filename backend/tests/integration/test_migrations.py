from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, make_url

from tests.integration.conftest import require_test_database

ALEMBIC_INI = Path(__file__).parents[2] / "alembic.ini"


def current_revision(database: Engine) -> str | None:
    # A separate connection: reading on the migration's own would leave a transaction open there,
    # which breaks migrations that create indexes CONCURRENTLY.
    with database.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def test_migrations_apply_reverse_and_match_the_models(empty_database: Engine) -> None:
    config = Config(ALEMBIC_INI)
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None

    with empty_database.connect() as connection:
        config.attributes["connection"] = connection

        command.upgrade(config, "head")
        assert current_revision(empty_database) == head
        command.check(config)  # raises if the models and migrations disagree

        command.downgrade(config, "base")
        assert current_revision(empty_database) is None
        assert set(inspect(empty_database).get_table_names()) <= {"alembic_version"}

        command.upgrade(config, "head")
        command.upgrade(config, "head")
        assert current_revision(empty_database) == head


def test_only_test_databases_can_be_dropped() -> None:
    with pytest.raises(ValueError, match="must end in '_test'"):
        require_test_database(make_url("postgresql://localhost/transcription"))
