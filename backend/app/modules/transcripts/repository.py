"""All database access for transcripts. The caller commits.

Every query for a user needs the owner, so nobody can reach another user's transcript.
"""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import Select, delete, select, update
from sqlalchemy.orm import Session

from app.modules.media.models import FileStatus, MediaFile
from app.modules.transcripts.models import Transcription, TranscriptionStatus, TranscriptSegment


def add(db: Session, transcription: Transcription) -> None:
    db.add(transcription)
    db.flush()


def _of_user(owner_id: UUID) -> Select[Transcription]:
    return (
        select(Transcription)
        .join(MediaFile, MediaFile.id == Transcription.media_file_id)
        .where(MediaFile.owner_id == owner_id, MediaFile.status == FileStatus.READY)
    )


def list_for_files(db: Session, owner_id: UUID, file_ids: Collection[UUID]) -> list[Transcription]:
    query = _of_user(owner_id).where(Transcription.media_file_id.in_(file_ids))
    return list(db.scalars(query))


def find_for_file(db: Session, owner_id: UUID, file_id: UUID) -> Transcription | None:
    return db.scalar(_of_user(owner_id).where(Transcription.media_file_id == file_id))


def lock_for_file(db: Session, owner_id: UUID, file_id: UUID) -> Transcription | None:
    query = _of_user(owner_id).where(Transcription.media_file_id == file_id)
    return db.scalar(query.with_for_update(of=Transcription))


def list_speakers(db: Session, transcription_id: UUID) -> list[int]:
    query = select(TranscriptSegment.speaker).where(
        TranscriptSegment.transcription_id == transcription_id
    )
    return list(db.scalars(query.distinct().order_by(TranscriptSegment.speaker)))


def list_segments(db: Session, transcription_id: UUID) -> list[TranscriptSegment]:
    query = select(TranscriptSegment).where(TranscriptSegment.transcription_id == transcription_id)
    return list(db.scalars(query.order_by(TranscriptSegment.position)))


def lock_segment(
    db: Session, owner_id: UUID, file_id: UUID, segment_id: UUID
) -> TranscriptSegment | None:
    transcriptions = _of_user(owner_id).where(Transcription.media_file_id == file_id)
    query = select(TranscriptSegment).where(
        TranscriptSegment.id == segment_id,
        TranscriptSegment.transcription_id.in_(transcriptions.with_only_columns(Transcription.id)),
    )
    return db.scalar(query.with_for_update())


def remove_edits(db: Session, transcription_id: UUID) -> None:
    db.execute(
        update(TranscriptSegment)
        .where(
            TranscriptSegment.transcription_id == transcription_id,
            TranscriptSegment.edited_text.is_not(None),
        )
        .values(edited_text=None, edited_words=None, version=TranscriptSegment.version + 1)
    )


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


def remove_for_file(db: Session, file_id: UUID) -> None:
    """Only for the worker. The segments go with it."""
    db.execute(delete(Transcription).where(Transcription.media_file_id == file_id))
