"""Decides who may do what with a file. Every query for a user asks here, and nothing else does."""

from enum import StrEnum
from uuid import UUID

from sqlalchemy import ColumnElement, and_, exists, func, or_

from app.modules.media.models import FileShare, MediaFile


class Access(StrEnum):
    """Each one includes those before it."""

    VIEWER = "viewer"  # listen and read
    EDITOR = "editor"  # also correct the text and download it
    OWNER = "owner"  # everything


def allows(user_id: UUID, needed: Access) -> ColumnElement[bool]:
    """For queries on media files: whether this user has at least the access that is needed."""
    is_owner = MediaFile.owner_id == user_id
    if needed is Access.OWNER:
        return is_owner
    roles = [Access.EDITOR] if needed is Access.EDITOR else [Access.VIEWER, Access.EDITOR]
    is_shared = exists().where(
        FileShare.media_file_id == MediaFile.id,
        FileShare.role.in_(roles),
        is_shared_with(user_id),
    )
    return or_(is_owner, is_shared)


def is_shared_with(user_id: UUID) -> ColumnElement[bool]:
    """For queries on shares: whether this one gives the user access now."""
    # The time right now: now() is when the transaction began, which may have waited for a lock.
    has_not_ended = or_(
        FileShare.expires_at.is_(None), FileShare.expires_at > func.clock_timestamp()
    )
    return and_(FileShare.user_id == user_id, has_not_ended)
