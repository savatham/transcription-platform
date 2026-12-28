"""Runs in the worker: deletes what is stored of a file that its user has deleted."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.integrations.storage import UPLOAD_LINK_SECONDS, Storage
from app.modules.jobs.service import enqueue
from app.modules.media import repository
from app.modules.media.models import MediaFile

REMOVE_NOW = "remove_media"
REMOVE_FINALLY = "remove_media_finally"

# Something can still arrive after a file is deleted: its upload link works again, a large upload
# can take hours, and another worker may be storing the prepared copy.
_NOTHING_ARRIVES_AFTER = timedelta(seconds=UPLOAD_LINK_SECONDS) + timedelta(hours=12)


def schedule_removal(db: Session, file: MediaFile) -> None:
    """The caller marks the file as deleted, and commits."""
    enqueue(db, REMOVE_NOW, file.id)
    enqueue(db, REMOVE_FINALLY, file.id, run_after=datetime.now(UTC) + _NOTHING_ARRIVES_AFTER)


def remove(engine: Engine, storage: Storage, file_id: UUID) -> None:
    """Safe to repeat. The row stays, because it leads to whatever still arrives."""
    with Session(engine) as db:
        file = repository.find_deleted(db, file_id)
        if file is None:
            return
        keys = [file.storage_key, prepared_key(file.storage_key)]
    for key in keys:
        storage.delete(key)


def remove_finally(engine: Engine, storage: Storage, file_id: UUID) -> None:
    remove(engine, storage, file_id)
    with Session(engine) as db:
        if file := repository.find_deleted(db, file_id):
            repository.remove(db, file)
        db.commit()


def prepared_key(storage_key: str) -> str:
    """Where the compact copy of a file is stored."""
    return f"{storage_key.replace('originals/', 'prepared/', 1)}.m4a"
