"""What was said in a recording."""

from enum import StrEnum
from typing import TypedDict
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Double, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class TranscriptionStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    TRANSCRIBED = "transcribed"
    FAILED = "failed"


class Transcription(TimestampMixin, Base):
    """At most one for each file, so that nothing is transcribed, or paid for, twice."""

    __tablename__ = "transcriptions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'transcribed', 'failed')", name="status"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    media_file_id: Mapped[UUID] = mapped_column(
        ForeignKey("media_files.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(Text, default=TranscriptionStatus.QUEUED)
    # Why it failed, in words for the user.
    problem: Mapped[str | None] = mapped_column(Text)
    # Set together with the segments.
    engine: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    audio_seconds: Mapped[float | None] = mapped_column(Double)
    # The names that the user gave, by speaker number. JSON has only texts as keys.
    speaker_names: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Counts the changes, so that an older browser tab cannot overwrite newer names.
    speakers_version: Mapped[int] = mapped_column(default=1, server_default="1")
    # Counts the changes to the text. Restoring the original counts too, so that an older browser
    # tab cannot mistake one text for another.
    text_version: Mapped[int] = mapped_column(default=0, server_default="0")


class TimedWord(TypedDict):
    text: str
    start: float
    end: float


class TranscriptSegment(TimestampMixin, Base):
    __tablename__ = "segments"
    __table_args__ = (
        UniqueConstraint("transcription_id", "position"),
        CheckConstraint("(edited_text IS NULL) = (edited_words IS NULL)", name="edited"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    transcription_id: Mapped[UUID] = mapped_column(
        ForeignKey("transcriptions.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column()
    speaker: Mapped[int] = mapped_column()
    text: Mapped[str] = mapped_column(Text)
    start_seconds: Mapped[float] = mapped_column(Double)
    end_seconds: Mapped[float] = mapped_column(Double)
    # Always read and changed together with their segment, so not a table of their own.
    words: Mapped[list[TimedWord]] = mapped_column(JSONB)
    # Where corrections were kept before `Paragraph`. No longer read; kept until that has proven
    # itself.
    edited_text: Mapped[str | None] = mapped_column(Text)
    edited_words: Mapped[list[TimedWord] | None] = mapped_column(JSONB(none_as_null=True))
    version: Mapped[int] = mapped_column(default=1, server_default="1")


class Paragraph(TimestampMixin, Base):
    """The text as its users have corrected it. A transcript has none until its first correction.

    That copies all segments, which themselves always keep what the engine heard.
    """

    __tablename__ = "paragraphs"

    transcription_id: Mapped[UUID] = mapped_column(
        ForeignKey("transcriptions.id", ondelete="CASCADE"), primary_key=True
    )
    # Chosen by the browser for new ones, so it is only unique within its transcript.
    id: Mapped[UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column()
    speaker: Mapped[int] = mapped_column()
    words: Mapped[list[TimedWord]] = mapped_column(JSONB)
    start_seconds: Mapped[float] = mapped_column(Double)
    end_seconds: Mapped[float] = mapped_column(Double)
    # The `text_version` of the transcript when it was last changed.
    version: Mapped[int] = mapped_column()
    # Kept without its words, so that its place is known if it comes back, and other tabs can be
    # told.
    is_removed: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Null for copies of what the engine heard, and once that user is gone.
    changed_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
