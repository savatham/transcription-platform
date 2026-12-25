"""Rules for uploading files: what is accepted, and when a file counts as uploaded."""

import unicodedata
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.config import FileType, Settings
from app.core.errors import AppError
from app.integrations.storage import Storage, UploadLink
from app.modules.media import repository
from app.modules.media.formats import BYTES_NEEDED, CONTENT_TYPES, content_matches
from app.modules.media.models import MediaFile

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


class FileNotFound(AppError):
    status, code, message = 404, "file_not_found", "File not found."


def start_upload(
    db: Session, storage: Storage, settings: Settings, owner_id: UUID, filename: str, size: int
) -> tuple[UUID, UploadLink]:
    """Return the new file's ID and where the browser must send it."""
    name = _clean_filename(filename)
    file_type = _find_type(name, settings.allowed_file_types)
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
        content_type=CONTENT_TYPES[file_type],
        size_bytes=size,
    )
    link = storage.create_upload_link(file.storage_key, size, file.content_type)
    repository.add_file(db, file)
    db.commit()
    return id, link


def finish_upload(db: Session, storage: Storage, owner_id: UUID, id: UUID) -> MediaFile:
    """Check what arrived, and add it to the user's files. Safe to repeat."""
    file = repository.find_file(db, owner_id, id)
    if file is None:
        raise FileNotFound
    if file.uploaded_at is not None:
        return file

    key, size, name = file.storage_key, file.size_bytes, file.original_filename
    db.commit()  # releases the database connection while waiting for the storage
    if storage.find_size(key) != size:
        raise UploadNotFinished
    start = storage.read_start(key, BYTES_NEEDED)
    if start is None:
        raise UploadNotFinished

    file = repository.lock_file(db, owner_id, id)
    if file is None:
        raise FileNotFound
    if file.uploaded_at is not None:  # a repeated request was faster
        return file
    # Not the current setting: the type was allowed when the upload started.
    file_type = _find_type(name, list(CONTENT_TYPES))
    if file_type is None or not content_matches(file_type, start):
        # The row stays, because the link still works for a while: whatever arrives through it
        # must remain traceable for the clean-up of unfinished uploads (#24).
        storage.delete(key)
        raise ContentMismatch
    file.uploaded_at = datetime.now(UTC)
    db.commit()
    return file


def list_files(db: Session, owner_id: UUID, limit: int, offset: int) -> tuple[list[MediaFile], int]:
    return repository.list_uploaded(db, owner_id, limit, offset)


def _clean_filename(filename: str) -> str:
    """Drop folders, and characters that could break or disguise the name on screen."""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    # Any kind of space, such as the narrow ones macOS puts in screen recordings.
    name = "".join(" " if unicodedata.category(c).startswith("Z") else c for c in name)
    return "".join(c for c in name if not _is_control(c)).strip()


def _is_control(character: str) -> bool:
    # The second group changes the direction of text, so "exe.mp3" could be shown as "3pm.exe".
    # Other invisible characters stay: several languages and emoji need them.
    return unicodedata.category(character) == "Cc" or character in _DIRECTION_CONTROLS


def _find_type(filename: str, allowed: list[FileType]) -> FileType | None:
    _, dot, extension = filename.rpartition(".")
    return next((t for t in allowed if dot and t == extension.lower()), None)


def _readable_size(size: int) -> str:
    for unit, name in ((1024**3, "GB"), (1024**2, "MB"), (1024, "KB")):
        if size >= unit:
            return f"{size / unit:.1f}".removesuffix(".0") + f" {name}"
    return f"{size} bytes"
