"""Rules for starting and reading transcriptions."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.jobs.service import enqueue, is_unfinished
from app.modules.media.models import FileStatus
from app.modules.media.service import lock_file
from app.modules.transcripts import repository
from app.modules.transcripts.models import Transcription, TranscriptionStatus, TranscriptSegment
from app.modules.transcripts.transcribing import JOB_KIND


class FileNotReady(AppError):
    status, code = 409, "file_not_ready"
    message = "This file cannot be transcribed, because it has not passed its checks."


class StillEnding(AppError):
    status, code = 409, "transcription_still_ending"
    message = "The last attempt is just ending. Please try again in a moment."


class TranscriptionNotFound(AppError):
    status, code = 404, "transcription_not_found"
    message = "This file has no transcript yet."


def start(db: Session, owner_id: UUID, file_id: UUID) -> Transcription:
    """Start, or try again after a failure. Repeating it changes nothing."""
    # The lock makes a second request wait until the first one has been saved.
    file = lock_file(db, owner_id, file_id)
    if file.status != FileStatus.READY:
        raise FileNotReady
    transcription = repository.find_for_file(db, owner_id, file_id)
    if transcription is None:
        transcription = Transcription(media_file_id=file_id)
        repository.add(db, transcription)
    elif transcription.status == TranscriptionStatus.FAILED:
        # The worker deletes a job just after its result is saved. It would delete a new one too.
        if is_unfinished(db, JOB_KIND, transcription.id):
            raise StillEnding
        transcription.status, transcription.problem = TranscriptionStatus.QUEUED, None
    else:
        return transcription
    enqueue(db, JOB_KIND, transcription.id)
    db.flush()
    db.refresh(transcription)
    db.expunge(transcription)  # returned as saved, whatever the worker does next
    db.commit()
    return transcription


def list_for_files(db: Session, owner_id: UUID, file_ids: list[UUID]) -> list[Transcription]:
    """Leaves out files without a transcription, and files that are not this user's."""
    return repository.list_for_files(db, owner_id, file_ids)


def read(
    db: Session, owner_id: UUID, file_id: UUID
) -> tuple[Transcription, list[TranscriptSegment]]:
    transcription = repository.find_for_file(db, owner_id, file_id)
    if transcription is None:
        raise TranscriptionNotFound
    return transcription, repository.list_segments(db, transcription.id)
