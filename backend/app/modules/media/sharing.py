"""Rules for giving other users access to a file, and for taking it away again."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.accounts.service import find_emails, find_user_id, parse_email
from app.modules.media import repository
from app.modules.media.access import Access
from app.modules.media.models import FileEvent, FileEventAction, FileShare, MediaFile
from app.modules.media.service import find_file, lock_file

Role = Literal["viewer", "editor"]

_LONGEST = timedelta(days=10 * 365)
# Of any kind, for each account. Every one is kept, so there must be an end.
_CHANGES_PER_HOUR = 200


class OwnFile(AppError):
    status, code, message = 422, "own_file", "This is your own address. The file is yours already."


class EndDatePassed(AppError):
    status, code, message = 422, "end_date_passed", "Choose an end date in the future."


class EndDateTooLate(AppError):
    status, code = 422, "end_date_too_late"
    message = "Choose an end date within ten years, or none."


class TooManyShareChanges(AppError):
    status, code = 429, "too_many_share_changes"
    message = "You have changed this many times in a short time. Please try again in an hour."


class TooManyInvitations(AppError):
    status, code = 429, "too_many_invitations"
    message = "You have shared with many people in a short time. Please try again in an hour."


@dataclass(frozen=True)
class OpenedFile:
    file: MediaFile
    access: Access
    # Only for a file of somebody else.
    shared_by: str | None = None
    shared_until: datetime | None = None


def open_file(db: Session, user_id: UUID, id: UUID) -> OpenedFile:
    """A file of this user, or one that is shared with them."""
    file = find_file(db, user_id, id, Access.VIEWER)
    if file.owner_id == user_id:
        return OpenedFile(file, Access.OWNER)
    share = repository.find_share_with(db, file.id, user_id)
    if share is None:  # taken away just now
        return OpenedFile(find_file(db, user_id, id, Access.OWNER), Access.OWNER)
    return _opened(file, share, find_emails(db, [file.owner_id]))


def list_shared_files(
    db: Session, user_id: UUID, limit: int, offset: int
) -> tuple[list[OpenedFile], int]:
    """What others share with this user, the newest first."""
    rows, total = repository.list_shared(db, user_id, limit, offset)
    emails = find_emails(db, {file.owner_id for file, _ in rows})
    return [_opened(file, share, emails) for file, share in rows], total


def _opened(file: MediaFile, share: FileShare, emails: dict[UUID, str]) -> OpenedFile:
    return OpenedFile(file, Access(share.role), emails[file.owner_id], share.expires_at)


def list_shares(db: Session, owner_id: UUID, file_id: UUID) -> list[FileShare]:
    find_file(db, owner_id, file_id, Access.OWNER)
    return repository.list_shares(db, file_id)


def share(
    db: Session,
    settings: Settings,
    owner_id: UUID,
    file_id: UUID,
    *,
    email: str,
    role: Role,
    expires_at: datetime | None,
) -> FileShare:
    """Share a file, or change how it is shared with someone. Safe to repeat.

    Nothing that the owner can see depends on whether the address has an account.
    """
    email = parse_email(email)
    now = datetime.now(UTC)
    if expires_at is not None and expires_at <= now:
        raise EndDatePassed
    if expires_at is not None and expires_at > now + _LONGEST:
        raise EndDateTooLate
    repository.wait_for_turn_to_share(db, owner_id)
    lock_file(db, owner_id, file_id, Access.OWNER)
    user_id = find_user_id(db, email)
    if user_id == owner_id:
        raise OwnFile

    share = repository.find_share(db, file_id, email)
    since = now - timedelta(hours=1)
    if share is None:
        if repository.count_invitations(db, owner_id, since) >= settings.invitations_per_hour:
            raise TooManyInvitations
        share = FileShare(media_file_id=file_id, email=email, role=role, expires_at=expires_at)
        _record(db, owner_id, share, FileEventAction.SHARED)
    elif (share.role, share.expires_at) != (role, expires_at):
        if repository.count_share_changes(db, owner_id, since) >= _CHANGES_PER_HOUR:
            raise TooManyShareChanges
        share.role, share.expires_at = role, expires_at
        _record(db, owner_id, share, FileEventAction.CHANGED)
    # Whoever signs up later gets access only when the owner shares again. That is not recorded,
    # or the history would tell that there is an account now.
    share.user_id = user_id
    repository.add_share(db, share)
    db.refresh(share)
    db.expunge(share)
    db.commit()
    return share


def stop_sharing(db: Session, owner_id: UUID, file_id: UUID, share_id: UUID) -> None:
    """Safe to repeat."""
    lock_file(db, owner_id, file_id, Access.OWNER)
    share = repository.find_share_by_id(db, file_id, share_id)
    if share is not None:
        _record(db, owner_id, share, FileEventAction.REMOVED)
        repository.remove_share(db, share)
    db.commit()


def _record(db: Session, actor_id: UUID, share: FileShare, action: FileEventAction) -> None:
    event = FileEvent(
        media_file_id=share.media_file_id,
        actor_id=actor_id,
        action=action,
        email=share.email,
        role=share.role,
        expires_at=share.expires_at,
    )
    repository.add_event(db, event)
