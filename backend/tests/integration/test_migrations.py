import json
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, make_url, text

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


def test_corrections_move_to_paragraphs(empty_database: Engine) -> None:
    config = Config(ALEMBIC_INI)
    ids = {name: str(uuid4()) for name in ("user", "corrected", "untouched", "one", "two", "three")}
    with empty_database.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "a7c4e19b52d8")
        connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at)"
                " VALUES (:user, 'a@example.com', 'unused', now(), now())"
            ),
            ids,
        )
        for name in ("corrected", "untouched"):
            values = {"id": ids[name], "user": ids["user"]}
            connection.execute(
                text(
                    "INSERT INTO media_files (id, owner_id, storage_key, original_filename, title,"
                    " content_type, size_bytes, status, created_at, updated_at)"
                    " VALUES (:id, :user, CAST(:id AS uuid)::text, 'a.mp3', 'a.mp3',"
                    " 'audio/mpeg', 1, 'ready', now(), now())"
                ),
                values,
            )
            connection.execute(
                text(
                    "INSERT INTO transcriptions (id, media_file_id, status, created_at, updated_at)"
                    " VALUES (:id, :id, 'transcribed', now(), now())"
                ),
                values,
            )
        for position, (name, owner, edited) in enumerate(
            [
                ("one", "corrected", "Hello."),
                ("two", "corrected", None),
                ("three", "untouched", None),
            ]
        ):
            words = [{"text": edited, "start": 1, "end": 2}] if edited else None
            connection.execute(
                text(
                    "INSERT INTO segments (id, transcription_id, position, speaker, text,"
                    " start_seconds, end_seconds, words, edited_text, edited_words, created_at,"
                    " updated_at) VALUES (:id, :owner, :position, 1, 'Heard.', 1, 2, :words,"
                    " :edited, :edited_words, now(), now())"
                ),
                {
                    "id": ids[name],
                    "owner": ids[owner],
                    "position": position,
                    "words": json.dumps([{"text": "Heard.", "start": 1, "end": 2}]),
                    "edited": edited,
                    "edited_words": words and json.dumps(words),
                },
            )
        connection.commit()

        command.upgrade(config, "head")

        rows = connection.execute(
            text(
                "SELECT id::text, words->0->>'text', version, changed_by::text"
                " FROM paragraphs ORDER BY position"
            )
        ).all()
        versions = connection.execute(
            text("SELECT id::text, text_version FROM transcriptions")
        ).all()
        connection.rollback()
    assert [tuple(row) for row in rows] == [
        (ids["one"], "Hello.", 1, ids["user"]),
        (ids["two"], "Heard.", 1, None),
    ]
    assert {tuple(row) for row in versions} == {(ids["corrected"], 1), (ids["untouched"], 0)}
