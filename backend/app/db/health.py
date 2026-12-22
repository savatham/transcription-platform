"""Database readiness probe."""

import logging

from sqlalchemy import URL, create_engine, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from app.db.session import CONNECT_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)


def is_database_available(url: URL) -> bool:
    """Report whether the database accepts a connection and answers a query; False on outages.

    Opens a new connection every time, so the connect timeout also covers a database that accepts
    connections but does not respond. The timeout applies per resolved address, and does not cover
    DNS lookup or a database that freezes after login.
    """
    engine = create_engine(
        url, poolclass=NullPool, connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS}
    )
    try:
        with engine.connect() as connection:
            connection.execute(select(1))
    except DBAPIError as error:
        logger.warning("Database readiness check failed: %s", error.orig)
        return False
    return True
