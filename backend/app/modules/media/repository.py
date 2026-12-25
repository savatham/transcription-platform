"""All database access for uploaded files. The caller commits.

Every query needs the owner, so nobody can reach another user's file.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.media.models import MediaFile


def add_file(db: Session, file: MediaFile) -> None:
    db.add(file)
    db.flush()


def find_file(db: Session, owner_id: UUID, id: UUID) -> MediaFile | None:
    return db.scalar(select(MediaFile).where(MediaFile.id == id, MediaFile.owner_id == owner_id))


def lock_file(db: Session, owner_id: UUID, id: UUID) -> MediaFile | None:
    """Read the file afresh and keep others from changing it until the caller commits."""
    query = select(MediaFile).where(MediaFile.id == id, MediaFile.owner_id == owner_id)
    return db.scalar(query.with_for_update(), execution_options={"populate_existing": True})


def list_uploaded(
    db: Session, owner_id: UUID, limit: int, offset: int
) -> tuple[list[MediaFile], int]:
    """Return one page, newest first, and the number of files in total."""
    mine = (MediaFile.owner_id == owner_id, MediaFile.uploaded_at.is_not(None))
    page = (
        select(MediaFile)
        .where(*mine)
        .order_by(MediaFile.uploaded_at.desc(), MediaFile.id)
        .limit(limit)
        .offset(offset)
    )
    total = db.scalars(select(func.count()).select_from(MediaFile).where(*mine)).one()
    return list(db.scalars(page)), total
