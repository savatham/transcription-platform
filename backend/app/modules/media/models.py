"""Audio and video files that users upload."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class MediaFile(TimestampMixin, Base):
    __tablename__ = "media_files"
    __table_args__ = (Index("ix_media_files_owner_id_uploaded_at", "owner_id", "uploaded_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Never contains the file name, which can be private.
    storage_key: Mapped[str] = mapped_column(Text, unique=True)
    original_filename: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # Null until the whole file has arrived and passed the checks.
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
