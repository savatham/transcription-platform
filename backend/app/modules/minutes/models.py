"""Every minute that was added or used. A balance is the sum of a user's entries."""

from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Reason(StrEnum):
    FREE = "free"
    TEST_PAYMENT = "test_payment"
    TRANSCRIPTION = "transcription"
    RETURNED = "returned"


class MinutesEntry(TimestampMixin, Base):
    """Never changed or deleted: a mistake is put right with another entry."""

    __tablename__ = "minutes_entries"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('free', 'test_payment', 'transcription', 'returned')", name="reason"
        ),
        CheckConstraint(
            "minutes <> 0 AND (reason = 'transcription') = (minutes < 0)", name="minutes"
        ),
        Index("ix_minutes_entries_user_id_created_at", "user_id", "created_at"),
        Index("ix_minutes_entries_created_at", "created_at"),  # what the whole site used today
        Index("ix_minutes_entries_transcription_id", "transcription_id"),
        # Free minutes are given once, whatever happens at the same time.
        Index(
            "uq_minutes_entries_free",
            "user_id",
            unique=True,
            postgresql_where=text("reason = 'free'"),
        ),
    )

    # Chosen by the browser for a test payment, so that sending it twice adds the minutes once.
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Below zero when they were used.
    minutes: Mapped[int] = mapped_column()
    reason: Mapped[str] = mapped_column(Text)
    # Not a foreign key: the entry stays when the transcription is deleted.
    transcription_id: Mapped[UUID | None] = mapped_column()
    # Null once the file is gone, and for minutes that were not about a file.
    media_file_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("media_files.id", ondelete="SET NULL")
    )
