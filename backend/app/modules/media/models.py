"""Audio and video files that users upload."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class FileStatus(StrEnum):
    UPLOADING = "uploading"
    CHECKING = "checking"
    READY = "ready"
    REFUSED = "refused"
    # Hidden from the user at once. The row goes when the stored files are certainly gone.
    DELETED = "deleted"


class MediaFile(TimestampMixin, Base):
    __tablename__ = "media_files"
    __table_args__ = (
        Index("ix_media_files_owner_id_uploaded_at", "owner_id", "uploaded_at"),
        UniqueConstraint("owner_id", "number"),
        CheckConstraint(
            "status IN ('uploading', 'checking', 'ready', 'refused', 'deleted')", name="status"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Never contains the file name, which can be private.
    storage_key: Mapped[str] = mapped_column(Text, unique=True)
    original_filename: Mapped[str] = mapped_column(Text)
    # What the user calls it. Starts as the file name.
    title: Mapped[str] = mapped_column(Text)
    # For people to refer to: "file 12". Given when the upload has finished.
    number: Mapped[int | None] = mapped_column()
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(
        Text, default=FileStatus.UPLOADING, server_default=FileStatus.UPLOADING
    )
    # Null until the whole file has arrived and its first bytes match its type.
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Why it was refused, in words for the user.
    problem: Mapped[str | None] = mapped_column(Text)
    # Measured, and set together with the prepared copy when the file is ready.
    duration_seconds: Mapped[float | None] = mapped_column(Double)
    prepared_key: Mapped[str | None] = mapped_column(Text)


class FileShare(TimestampMixin, Base):
    """Somebody who may use a file that is not theirs. Access is decided in access.py."""

    __tablename__ = "file_shares"
    __table_args__ = (
        UniqueConstraint("media_file_id", "email"),
        CheckConstraint("role IN ('viewer', 'editor')", name="role"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    media_file_id: Mapped[UUID] = mapped_column(ForeignKey("media_files.id", ondelete="CASCADE"))
    # What the owner typed, trimmed and in lower case.
    email: Mapped[str] = mapped_column(Text)
    # Null if the address had no account. The owner is never told, and nobody has access then.
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    role: Mapped[str] = mapped_column(Text)
    # Null means until the owner takes it away.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FileEventAction(StrEnum):
    SHARED = "shared"
    CHANGED = "changed"
    REMOVED = "removed"
    # These say nothing about access, so they have no address and no role.
    TEXT_CHANGED = "text_changed"
    SPEAKERS_NAMED = "speakers_named"
    RESTORED = "restored"


class FileEvent(TimestampMixin, Base):
    """What was done with a file, by whom and when. Never changed. Goes together with its file."""

    __tablename__ = "file_events"
    __table_args__ = (
        CheckConstraint(
            "action IN ('shared', 'changed', 'removed', 'text_changed', 'speakers_named',"
            " 'restored')",
            name="action",
        ),
        CheckConstraint("role IN ('viewer', 'editor')", name="role"),
        CheckConstraint(
            "CASE WHEN action IN ('shared', 'changed', 'removed')"
            " THEN email IS NOT NULL AND role IS NOT NULL"
            " ELSE email IS NULL AND role IS NULL AND expires_at IS NULL END",
            name="access",
        ),
        Index("ix_file_events_media_file_id_created_at", "media_file_id", "created_at"),
        Index("ix_file_events_actor_id_created_at", "actor_id", "created_at"),  # the hourly limit
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    media_file_id: Mapped[UUID] = mapped_column(ForeignKey("media_files.id", ondelete="CASCADE"))
    # Null once that user is gone.
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(Text)
    # Who got or lost access, and which. Null if it was not about access.
    email: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
