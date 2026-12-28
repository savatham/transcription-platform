"""The background worker: `python -m app.workers.main`. Runs one job at a time.

Start more of them to do more at once, each in its own container.
"""

import logging
import signal
import time
from functools import partial
from types import FrameType

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db import models  # noqa: F401
from app.db.session import get_engine
from app.integrations.storage import get_storage
from app.modules.jobs.service import Handler, StopWorker, run_next
from app.modules.media import preparation, removal

IDLE_SECONDS = 1
DATABASE_RETRY_SECONDS = 5

logger = logging.getLogger("app.worker")


def _stop(signal_number: int, frame: FrameType | None) -> None:
    raise StopWorker


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    engine, storage = get_engine(), get_storage()
    handlers = {
        preparation.JOB_KIND: Handler(
            run=partial(preparation.prepare, engine, storage, settings),
            give_up=partial(preparation.give_up, engine),
        ),
        # Never given up: users must be able to rely on their recordings being gone.
        removal.REMOVE_NOW: Handler(partial(removal.remove, engine, storage), give_up=None),
        removal.REMOVE_FINALLY: Handler(
            partial(removal.remove_finally, engine, storage), give_up=None
        ),
    }
    preparation.remove_leftovers()
    logger.info("Worker started")
    try:
        while True:
            try:
                if not run_next(engine, handlers):
                    time.sleep(IDLE_SECONDS)
            except SQLAlchemyError:
                logger.exception("The database did not answer, will try again")
                time.sleep(DATABASE_RETRY_SECONDS)
    except StopWorker:
        logger.info("Worker stopped")


if __name__ == "__main__":
    main()
