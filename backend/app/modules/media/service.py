"""Rules for uploading files: what is accepted, and when a file counts as uploaded."""

import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import NoReturn
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.config import FileType, Settings
from app.core.errors import AppError
from app.integrations.storage import Storage, UploadLink
from app.modules.accounts.service import next_file_number
from app.modules.jobs.service import enqueue
from app.modules.media import repository
from app.modules.media.access import Access
from app.modules.media.formats import BYTES_NEEDED, CONTENT_TYPES, content_matches, find_type
from app.modules.media.models import FileStatus, MediaFile
from app.modules.media.preparation import JOB_KIND
from app.modules.media.removal import schedule_removal

_DIRECTION_CONTROLS = frozenset(
    "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)


class FileTooLarge(AppError):
    status, code = 413, "file_too_large"

    def __init__(self, limit: int) -> None:
        self.message = f"This file is too large. The limit is {_readable_size(limit)}."


class UnsupportedType(AppError):
    status, code = 415, "unsupported_file_type"

    def __init__(self, allowed: list[FileType]) -> None:
        names = ", ".join(name.upper() for name in allowed)
        self.message = f"This type of file is not supported. Use one of these: {names}."


class ContentMismatch(AppError):
    status, code = 422, "file_content_mismatch"
    message = "This does not look like a real audio or video file of its type. It was not saved."


class UploadNotFinished(AppError):
    status, code = 409, "upload_not_finished"
    message = "The file has not arrived completely. Please upload it again."


class InvalidTitle(AppError):
    status, code, message = 422, "invalid_title", "Enter a name."


class FileNotFound(AppError):
    status, code, message = 404, "file_not_found", "File not found."


class NotAllowed(AppError):
    """Only for people who may see the file. For all others it does not exist."""

    status, code = 403, "not_allowed"
    message = "The owner of this file has not allowed you to do this."


def start_upload(
    db: Session, storage: Storage, settings: Settings, owner_id: UUID, filename: str, size: int
) -> tuple[UUID, UploadLink]:
    """Return the new file's ID and where the browser must send it."""
    name = _clean_filename(filename)
    file_type = find_type(name, settings.allowed_file_types)
    if file_type is None:
        raise UnsupportedType(settings.allowed_file_types)
    if size > settings.max_upload_bytes:
        raise FileTooLarge(settings.max_upload_bytes)

    id = uuid4()
    file = MediaFile(
        id=id,
        owner_id=owner_id,
        storage_key=f"originals/{owner_id}/{id}",
        original_filename=name,
        title=name,
        content_type=CONTENT_TYPES[file_type],
        size_bytes=size,
    )
    link = storage.create_upload_link(file.storage_key, size, file.content_type)
    repository.add_file(db, file)
    db.commit()
    return id, link


def finish_upload(db: Session, storage: Storage, owner_id: UUID, id: UUID) -> MediaFile:
    """Add what arrived to the user's files, and have the worker check it. Safe to repeat."""
    file = repository.find_file(db, owner_id, id, Access.OWNER)
    if file is None:
        refuse(db, owner_id, id)
    if file.uploaded_at is not None:
        return file

    key, size, name = file.storage_key, file.size_bytes, file.original_filename
    db.commit()  # releases the database connection while waiting for the storage
    if storage.find_size(key) != size:
        raise UploadNotFinished
    start = storage.read_start(key, BYTES_NEEDED)
    if start is None:
        raise UploadNotFinished

    file = repository.lock_file(db, owner_id, id, Access.OWNER)
    if file is None:
        raise FileNotFound
    if file.uploaded_at is not None:  # a repeated request was faster
        return file
    # Not the current setting: the type was allowed when the upload started.
    file_type = find_type(name, list(CONTENT_TYPES))
    if file_type is None or not content_matches(file_type, start):
        # The row stays, because the link still works for a while: whatever arrives through it
        # must remain traceable for the clean-up of unfinished uploads (#24).
        storage.delete(key)
        raise ContentMismatch
    file.uploaded_at = datetime.now(UTC)
    file.status = FileStatus.CHECKING
    file.number = next_file_number(db, owner_id)
    enqueue(db, JOB_KIND, file.id)
    return _commit(db, file)


@dataclass(frozen=True)
class FileLinks:
    """Links to the stored files. They work for anyone who has them, until they expire."""

    sound_url: str | None
    video_url: str | None
    download_url: str | None


def find_file(db: Session, user_id: UUID, id: UUID, needed: Access) -> MediaFile:
    file = repository.find_file(db, user_id, id, needed)
    if file is None or file.status == FileStatus.UPLOADING:
        refuse(db, user_id, id)
    return file


def lock_file(db: Session, user_id: UUID, id: UUID, needed: Access) -> MediaFile:
    """Keep the file from being changed or deleted until the caller commits."""
    file = repository.lock_file(db, user_id, id, needed)
    if file is None or file.status == FileStatus.UPLOADING:
        refuse(db, user_id, id)
    return file


def refuse(db: Session, user_id: UUID, id: UUID) -> NoReturn:
    """Someone who has no access at all must not learn that the file exists."""
    file = repository.find_file(db, user_id, id, Access.VIEWER)
    if file is None or file.owner_id == user_id:
        raise FileNotFound
    raise NotAllowed


def create_links(db: Session, storage: Storage, user_id: UUID, id: UUID) -> FileLinks:
    """There is nothing to play or download until the file is ready."""
    file = find_file(db, user_id, id, Access.VIEWER)
    if file.status != FileStatus.READY or file.prepared_key is None:
        return FileLinks(None, None, None)
    sound_url = storage.create_download_link(file.prepared_key)
    if file.owner_id != user_id:  # the original, which a video plays from, is only for its owner
        return FileLinks(sound_url, None, None)
    is_video = file.content_type.startswith("video/")
    return FileLinks(
        sound_url=sound_url,
        video_url=storage.create_download_link(file.storage_key) if is_video else None,
        download_url=storage.create_download_link(file.storage_key, file.original_filename),
    )


def rename_file(db: Session, owner_id: UUID, id: UUID, title: str) -> MediaFile:
    title = _clean_text(title)
    if not title:
        raise InvalidTitle
    file = lock_file(db, owner_id, id, Access.OWNER)
    file.title = title
    return _commit(db, file)


def delete_file(db: Session, owner_id: UUID, id: UUID) -> None:
    """Hide the file at once and have the worker delete what is stored. Also cancels an upload."""
    file = repository.lock_file(db, owner_id, id, Access.OWNER)
    if file is None:
        refuse(db, owner_id, id)
    file.status = FileStatus.DELETED
    schedule_removal(db, file)
    db.commit()


def _commit(db: Session, file: MediaFile) -> MediaFile:
    """Return the file as we saved it, even if it is deleted right after."""
    db.flush()
    db.refresh(file)
    db.expunge(file)
    db.commit()
    return file


def list_files(db: Session, owner_id: UUID, limit: int, offset: int) -> tuple[list[MediaFile], int]:
    return repository.list_uploaded(db, owner_id, limit, offset)


def _clean_filename(filename: str) -> str:
    return _clean_text(filename.replace("\\", "/").rsplit("/", 1)[-1])


def _clean_text(name: str) -> str:
    """Drop characters that could break or disguise a name on screen."""
    # Any kind of space, such as the narrow ones macOS puts in screen recordings.
    name = "".join(" " if unicodedata.category(c).startswith("Z") else c for c in name)
    return "".join(c for c in name if not _is_control(c)).strip()


def _is_control(character: str) -> bool:
    # The second group changes the direction of text, so "exe.mp3" could be shown as "3pm.exe".
    # Other invisible characters stay: several languages and emoji need them.
    return unicodedata.category(character) == "Cc" or character in _DIRECTION_CONTROLS


def _readable_size(size: int) -> str:
    for unit, name in ((1024**3, "GB"), (1024**2, "MB"), (1024, "KB")):
        if size >= unit:
            return f"{size / unit:.1f}".removesuffix(".0") + f" {name}"
    return f"{size} bytes"
