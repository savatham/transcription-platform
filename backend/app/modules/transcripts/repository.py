"""All database access for transcripts. The caller commits.

Every query for a user says what access it needs, so nobody can reach a transcript that is not
shared with them.
"""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import Select, Text, cast, column, delete, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session, defer, undefer

from app.modules.media.access import Access, allows
from app.modules.media.models import FileStatus, MediaFile
from app.modules.transcripts.models import (
    Paragraph,
    Transcription,
    TranscriptionStatus,
    TranscriptSegment,
)


def add(db: Session, transcription: Transcription) -> None:
    db.add(transcription)
    db.flush()


def _for_user(user_id: UUID, needed: Access) -> Select[Transcription]:
    return (
        select(Transcription)
        .join(MediaFile, MediaFile.id == Transcription.media_file_id)
        .where(allows(user_id, needed), MediaFile.status == FileStatus.READY)
    )


def list_for_files(db: Session, user_id: UUID, file_ids: Collection[UUID]) -> list[Transcription]:
    query = _for_user(user_id, Access.VIEWER).where(Transcription.media_file_id.in_(file_ids))
    return list(db.scalars(query))


def find_for_file(
    db: Session, user_id: UUID, file_id: UUID, needed: Access
) -> Transcription | None:
    return db.scalar(_for_user(user_id, needed).where(Transcription.media_file_id == file_id))


def lock_for_file(
    db: Session, user_id: UUID, file_id: UUID, needed: Access
) -> Transcription | None:
    query = _for_user(user_id, needed).where(Transcription.media_file_id == file_id)
    return db.scalar(query.with_for_update(of=Transcription))


def list_segments(db: Session, transcription_id: UUID) -> list[TranscriptSegment]:
    query = select(TranscriptSegment).where(TranscriptSegment.transcription_id == transcription_id)
    return list(db.scalars(query.order_by(TranscriptSegment.position)))


def list_paragraphs(
    db: Session, transcription_id: UUID, *, removed: bool = False, words: bool = True
) -> list[Paragraph]:
    """Without `words`, they are read when needed: those of a whole transcript are a lot."""
    query = select(Paragraph).where(Paragraph.transcription_id == transcription_id)
    if not removed:
        query = query.where(~Paragraph.is_removed)
    if not words:
        query = query.options(defer(Paragraph.words))
    return list(db.scalars(query.order_by(Paragraph.position)))


def load_words(db: Session, transcription_id: UUID, ids: Collection[UUID]) -> None:
    """At once, for paragraphs that were listed without."""
    query = select(Paragraph).where(
        Paragraph.transcription_id == transcription_id, Paragraph.id.in_(ids)
    )
    db.scalars(query.options(undefer(Paragraph.words))).all()


def measure(db: Session, transcription_id: UUID) -> tuple[int, int]:
    """The characters of the text, and the bytes that its words take with their times."""
    word = func.jsonb_array_elements(Paragraph.words).table_valued(column("value", JSONB)).alias()
    length = func.sum(func.length(word.c.value["text"].astext) + 1)
    characters = select(length).select_from(word).correlate(Paragraph).scalar_subquery()
    size = func.octet_length(cast(Paragraph.words, Text))
    query = select(func.sum(characters), func.sum(size)).where(
        Paragraph.transcription_id == transcription_id, ~Paragraph.is_removed
    )
    row = db.execute(query).one()
    return int(row[0] or 0), int(row[1] or 0)


def add_paragraphs(db: Session, paragraphs: Collection[Paragraph]) -> None:
    db.add_all(paragraphs)


def remove_paragraph(db: Session, paragraph: Paragraph) -> None:
    db.delete(paragraph)


def has_paragraphs(db: Session, transcription_id: UUID) -> bool:
    """Whether the text was ever corrected."""
    query = select(Paragraph.id).where(Paragraph.transcription_id == transcription_id)
    return db.scalar(query.limit(1)) is not None


def remove_paragraphs(db: Session, transcription_id: UUID) -> None:
    db.execute(delete(Paragraph).where(Paragraph.transcription_id == transcription_id))


def lock_unfinished(db: Session, id: UUID) -> tuple[Transcription, MediaFile] | None:
    """Only for the worker. None if it is finished, or its file was deleted meanwhile."""
    query = (
        select(Transcription, MediaFile)
        .join(MediaFile, MediaFile.id == Transcription.media_file_id)
        .where(
            Transcription.id == id,
            Transcription.status.in_((TranscriptionStatus.QUEUED, TranscriptionStatus.PROCESSING)),
            MediaFile.status == FileStatus.READY,
        )
        .with_for_update()
    )
    row = db.execute(query).one_or_none()
    return (row[0], row[1]) if row else None


def add_segments(db: Session, segments: list[TranscriptSegment]) -> None:
    db.add_all(segments)


def lock_queued(db: Session, file_id: UUID) -> UUID | None:
    """Only for the worker. The ID of a transcription that no worker has begun."""
    query = select(Transcription.id).where(
        Transcription.media_file_id == file_id, Transcription.status == TranscriptionStatus.QUEUED
    )
    return db.scalar(query.with_for_update())


def remove_for_file(db: Session, file_id: UUID) -> None:
    """Only for the worker. The segments go with it."""
    db.execute(delete(Transcription).where(Transcription.media_file_id == file_id))
