"""All database access for uploaded files. The caller commits.

Every query for a user needs the owner, so nobody can reach another user's file.
"""

from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.modules.media.models import FileStatus, MediaFile

HIDDEN = (FileStatus.UPLOADING, FileStatus.DELETED)


def add_file(db: Session, file: MediaFile) -> None:
    db.add(file)
    db.flush()


def _of_user(owner_id: UUID) -> Select[MediaFile]:
    return select(MediaFile).where(
        MediaFile.owner_id == owner_id, MediaFile.status != FileStatus.DELETED
    )


def find_file(db: Session, owner_id: UUID, id: UUID) -> MediaFile | None:
    return db.scalar(_of_user(owner_id).where(MediaFile.id == id))


def lock_file(db: Session, owner_id: UUID, id: UUID) -> MediaFile | None:
    """Read the file afresh and keep others from changing it until the caller commits."""
    query = _of_user(owner_id).where(MediaFile.id == id)
    return db.scalar(query.with_for_update(), execution_options={"populate_existing": True})


def find_unchecked(db: Session, id: UUID, *, lock: bool = False) -> MediaFile | None:
    """Only for the worker, which acts for every user."""
    query = select(MediaFile).where(MediaFile.id == id, MediaFile.status == FileStatus.CHECKING)
    return db.scalar(query.with_for_update() if lock else query)


def find_deleted(db: Session, id: UUID) -> MediaFile | None:
    """Only for the worker."""
    return db.scalar(
        select(MediaFile).where(MediaFile.id == id, MediaFile.status == FileStatus.DELETED)
    )


def is_gone(db: Session, id: UUID) -> bool:
    """Only for the worker: whether the user has deleted this file."""
    status = db.scalar(select(MediaFile.status).where(MediaFile.id == id))
    return status in (None, FileStatus.DELETED)


def remove(db: Session, file: MediaFile) -> None:
    db.delete(file)


def list_uploaded(
    db: Session, owner_id: UUID, limit: int, offset: int
) -> tuple[list[MediaFile], int]:
    """Return one page, newest first, and the number of files in total."""
    mine = (MediaFile.owner_id == owner_id, MediaFile.status.not_in(HIDDEN))
    page = (
        select(MediaFile)
        .where(*mine)
        .order_by(MediaFile.uploaded_at.desc(), MediaFile.id)
        .limit(limit)
        .offset(offset)
    )
    total = db.scalars(select(func.count()).select_from(MediaFile).where(*mine)).one()
    return list(db.scalars(page)), total
