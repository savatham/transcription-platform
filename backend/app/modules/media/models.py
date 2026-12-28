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
