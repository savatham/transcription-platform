import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from app.core.logging import describe_exception


def test_a_database_error_names_the_constraint_but_not_the_data(empty_database: Engine) -> None:
    row = {"email": "jane@example.com"}
    with empty_database.connect() as connection:
        connection.execute(text("CREATE TABLE people (email text CONSTRAINT uq_email UNIQUE)"))
        insert = text("INSERT INTO people VALUES (:email)")
        connection.execute(insert, row)
        with pytest.raises(IntegrityError) as error:
            connection.execute(insert, row)

    description = describe_exception(error.value)
    assert "sqlstate=23505" in description
    assert "uq_email" in description
    assert "jane@example.com" not in description
