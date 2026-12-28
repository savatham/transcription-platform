"""Runs in the worker: checks an uploaded file and makes the copy we transcribe and play."""

import logging
from contextlib import suppress
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory, gettempdir
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.audio import NoSound, UnreadableAudio, make_compact_copy
from app.integrations.storage import Storage, StorageUnavailable
from app.modules.media import repository
from app.modules.media.formats import CONTENT_TYPES, find_type
from app.modules.media.models import FileStatus
from app.modules.media.removal import prepared_key

JOB_KIND = "prepare_media"

_FOLDER_PREFIX = "prepare-media-"

# Encoding can make a recording slightly longer.
_TOLERANCE_SECONDS = 1

logger = logging.getLogger(__name__)


class Refused(Exception):
    """The file cannot be used. The message is shown to the user."""

    def __init__(self, message: str, *, keep_original: bool = False) -> None:
        super().__init__(message)
        self.keep_original = keep_original


def prepare(engine: Engine, storage: Storage, settings: Settings, file_id: UUID) -> None:
    """Safe to repeat: it always writes to the same place, and only the first result counts."""
    with Session(engine) as db:
        file = repository.find_unchecked(db, file_id)
        if file is None:  # already checked, or deleted meanwhile
            return
        original, name = file.storage_key, file.original_filename
    prepared = prepared_key(original)

    try:
        seconds = _check_and_copy(storage, settings, original, name, prepared)
    except Refused as problem:
        _save(engine, file_id, FileStatus.REFUSED, problem=str(problem))
        if not problem.keep_original:
            # Of no use to anyone. If this fails, the row still leads the clean-up to the file.
            with suppress(StorageUnavailable):
                storage.delete(original)
    else:
        _save(engine, file_id, FileStatus.READY, seconds=seconds, prepared=prepared)
        with Session(engine) as db:
            deleted_meanwhile = repository.is_gone(db, file_id)
        if deleted_meanwhile:
            storage.delete(prepared)


def remove_leftovers() -> None:
    """Delete downloads that a killed worker left on this machine. Call before starting work."""
    for folder in Path(gettempdir()).glob(f"{_FOLDER_PREFIX}*"):
        rmtree(folder, ignore_errors=True)


def give_up(engine: Engine, file_id: UUID) -> None:
    problem = "Something went wrong on our side while checking this file. Please upload it again."
    _save(engine, file_id, FileStatus.REFUSED, problem=problem)


def _check_and_copy(
    storage: Storage, settings: Settings, original: str, name: str, prepared: str
) -> float:
    file_type = find_type(name, list(CONTENT_TYPES))
    if file_type is None:
        raise Refused("This type of file is not supported.")
    limit = settings.max_audio_duration_seconds
    with TemporaryDirectory(prefix=_FOLDER_PREFIX) as folder:
        source, target = Path(folder, "original"), Path(folder, "prepared")
        storage.download(original, source)
        try:
            # A little more than allowed, to see that it goes on without converting all of it.
            seconds = make_compact_copy(source, file_type, target, limit + 2 * _TOLERANCE_SECONDS)
        except NoSound:
            raise Refused("This file has no sound, so there is nothing to transcribe.") from None
        except UnreadableAudio:
            # Kept in case we are wrong about it.
            message = "We could not read this file. It may be damaged."
            raise Refused(message, keep_original=True) from None
        if seconds > limit + _TOLERANCE_SECONDS:
            raise Refused(f"This recording is too long. The limit is {_readable_time(limit)}.")
        storage.upload(target, prepared, "audio/mp4")
    return min(seconds, limit)


def _save(
    engine: Engine,
    file_id: UUID,
    status: FileStatus,
    *,
    seconds: float | None = None,
    prepared: str | None = None,
    problem: str | None = None,
) -> None:
    with Session(engine) as db:
        file = repository.find_unchecked(db, file_id, lock=True)
        if file is None:
            return
        file.status, file.problem = status, problem
        file.duration_seconds, file.prepared_key = seconds, prepared
        db.commit()
    logger.info("File checked", extra={"context": {"file_id": file_id, "status": status}})


def _readable_time(seconds: int) -> str:
    for unit, name in ((3600, "hour"), (60, "minute"), (1, "second")):
        if seconds % unit == 0:
            count = seconds // unit
            return f"{count} {name}{'' if count == 1 else 's'}"
    raise AssertionError("every whole number is divisible by 1")
