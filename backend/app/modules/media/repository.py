"""All database access for uploaded files. The caller commits.

Every query for a user says what access it needs, so nobody can reach a file that is not shared
with them.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.modules.media.access import Access, allows, is_shared_with
from app.modules.media.models import (
    FileEvent,
    FileEventAction,
    FileShare,
    FileStatus,
    MediaFile,
)

_ABOUT_ACCESS = (FileEventAction.SHARED, FileEventAction.CHANGED, FileEventAction.REMOVED)
HIDDEN = (FileStatus.UPLOADING, FileStatus.DELETED)


def add_file(db: Session, file: MediaFile) -> None:
    db.add(file)
    db.flush()


def _for_user(user_id: UUID, needed: Access) -> Select[MediaFile]:
    return select(MediaFile).where(allows(user_id, needed), MediaFile.status != FileStatus.DELETED)


def find_file(db: Session, user_id: UUID, id: UUID, needed: Access) -> MediaFile | None:
    return db.scalar(_for_user(user_id, needed).where(MediaFile.id == id))


def lock_file(db: Session, user_id: UUID, id: UUID, needed: Access) -> MediaFile | None:
    """Read the file afresh and keep others from changing it until the caller commits."""
    query = _for_user(user_id, needed).where(MediaFile.id == id)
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


def list_shared(
    db: Session, user_id: UUID, limit: int, offset: int
) -> tuple[list[tuple[MediaFile, FileShare]], int]:
    """Files of others that this user has access to now, those shared last first."""
    shared = (
        select(MediaFile, FileShare)
        .join(FileShare, FileShare.media_file_id == MediaFile.id)
        .where(is_shared_with(user_id), MediaFile.status.not_in(HIDDEN))
    )
    page = shared.order_by(FileShare.created_at.desc(), FileShare.id).limit(limit).offset(offset)
    total = db.scalars(select(func.count()).select_from(shared.subquery())).one()
    return [(file, share) for file, share in db.execute(page)], total


def find_share_with(db: Session, file_id: UUID, user_id: UUID) -> FileShare | None:
    """How the file is shared with this user now."""
    return db.scalar(
        select(FileShare).where(FileShare.media_file_id == file_id, is_shared_with(user_id))
    )


def list_shares(db: Session, file_id: UUID) -> list[FileShare]:
    query = select(FileShare).where(FileShare.media_file_id == file_id)
    return list(db.scalars(query.order_by(FileShare.created_at, FileShare.id)))


def find_share(db: Session, file_id: UUID, email: str) -> FileShare | None:
    return db.scalar(
        select(FileShare).where(FileShare.media_file_id == file_id, FileShare.email == email)
    )


def find_share_by_id(db: Session, file_id: UUID, id: UUID) -> FileShare | None:
    return db.scalar(
        select(FileShare).where(FileShare.media_file_id == file_id, FileShare.id == id)
    )


def add_share(db: Session, share: FileShare) -> None:
    db.add(share)
    db.flush()


def remove_share(db: Session, share: FileShare) -> None:
    db.delete(share)


def add_event(db: Session, event: FileEvent) -> None:
    db.add(event)


def wait_for_turn_to_share(db: Session, owner_id: UUID) -> None:
    """Until the caller commits, other invitations by this user wait here, so none is miscounted."""
    key = f"sharing {owner_id}"
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))


def has_event(
    db: Session, file_id: UUID, actor_id: UUID, action: FileEventAction, since: datetime
) -> bool:
    query = select(FileEvent.id).where(
        FileEvent.media_file_id == file_id,
        FileEvent.actor_id == actor_id,
        FileEvent.action == action,
        FileEvent.created_at > since,
    )
    return db.scalar(query.limit(1)) is not None


def find_last_turn(db: Session, file_id: UUID) -> datetime | None:
    """When the original was last restored, or somebody last got, changed or lost access."""
    return db.scalar(
        select(func.max(FileEvent.created_at)).where(
            FileEvent.media_file_id == file_id,
            FileEvent.action.in_((FileEventAction.RESTORED, *_ABOUT_ACCESS)),
        )
    )


def list_events(db: Session, file_id: UUID, limit: int, offset: int) -> tuple[list[FileEvent], int]:
    """Return one page, newest first, and the number of events in total."""
    of_file = FileEvent.media_file_id == file_id
    newest_first = select(FileEvent).where(of_file).order_by(FileEvent.created_at.desc())
    page = newest_first.order_by(FileEvent.id).limit(limit).offset(offset)
    total = db.scalars(select(func.count()).select_from(FileEvent).where(of_file)).one()
    return list(db.scalars(page)), total


def count_share_changes(db: Session, actor_id: UUID, since: datetime) -> int:
    query = (
        select(func.count())
        .select_from(FileEvent)
        .where(
            FileEvent.actor_id == actor_id,
            FileEvent.action.in_(_ABOUT_ACCESS),
            FileEvent.created_at >= since,
        )
    )
    return db.scalars(query).one()


def count_invitations(db: Session, owner_id: UUID, since: datetime) -> int:
    """Also those that were taken back."""
    query = (
        select(func.count())
        .select_from(FileEvent)
        .where(
            FileEvent.actor_id == owner_id,
            FileEvent.action == FileEventAction.SHARED,
            FileEvent.created_at >= since,
        )
    )
    return db.scalars(query).one()
