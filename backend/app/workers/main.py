"""The background worker: `python -m app.workers.main`. Runs one job at a time.

Start more of them to do more at once, each in its own container.
"""

import logging
import signal
import time
from functools import partial
from types import FrameType
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.scratch import remove_leftovers
from app.db import models  # noqa: F401
from app.db.session import get_engine
from app.integrations.asr.base import AsrEngine
from app.integrations.asr.factory import create_asr_engine
from app.integrations.storage import Storage, get_storage
from app.modules.jobs.service import Handler, StopWorker, run_next
from app.modules.media import preparation, removal
from app.modules.transcripts import transcribing

IDLE_SECONDS = 1
DATABASE_RETRY_SECONDS = 5

logger = logging.getLogger("app.worker")


def create_handlers(
    engine: Engine, storage: Storage, asr: AsrEngine, settings: Settings
) -> dict[str, Handler]:
    def remove(file_id: UUID) -> None:
        # The text first, so that a storage outage does not delay it.
        transcribing.remove(engine, file_id)
        removal.remove(engine, storage, file_id)

    def remove_finally(file_id: UUID) -> None:
        # After a long outage, this can be the first of the two to run. Minutes must be returned
        # before the file's row takes the transcription with it.
        transcribing.remove(engine, file_id)
        removal.remove_finally(engine, storage, file_id)

    return {
        preparation.JOB_KIND: Handler(
            run=partial(preparation.prepare, engine, storage, settings),
            give_up=partial(preparation.give_up, engine),
        ),
        transcribing.JOB_KIND: Handler(
            run=partial(transcribing.transcribe, engine, storage, asr),
            give_up=partial(transcribing.give_up, engine),
        ),
        # Never given up: users must be able to rely on their recordings being gone.
        removal.REMOVE_NOW: Handler(remove, give_up=None),
        removal.REMOVE_FINALLY: Handler(remove_finally, give_up=None),
    }


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    is_stopping = False

    def stop(signal_number: int, frame: FrameType | None) -> None:
        # Remembered too: a library that is interrupted can replace the exception with its own.
        nonlocal is_stopping
        is_stopping = True
        raise StopWorker

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    engine = get_engine()
    handlers = create_handlers(engine, get_storage(), create_asr_engine(settings), settings)
    remove_leftovers()
    logger.info("Worker started")
    try:
        while not is_stopping:
            try:
                if not run_next(engine, handlers):
                    time.sleep(IDLE_SECONDS)
            except SQLAlchemyError:
                if is_stopping:
                    break
                logger.exception("The database did not answer, will try again")
                time.sleep(DATABASE_RETRY_SECONDS)
    except StopWorker:
        pass
    logger.info("Worker stopped")


if __name__ == "__main__":
    main()
