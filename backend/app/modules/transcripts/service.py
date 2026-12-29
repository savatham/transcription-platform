"""Rules for starting and reading transcriptions."""

import re
from collections.abc import Collection, Mapping
from threading import BoundedSemaphore
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.jobs.service import enqueue, is_unfinished
from app.modules.media.models import FileStatus
from app.modules.media.service import find_file, lock_file
from app.modules.transcripts import repository
from app.modules.transcripts.documents import (
    DocumentFormat,
    Passage,
    Transcript,
    describe_recording,
    write,
)
from app.modules.transcripts.models import Transcription, TranscriptionStatus, TranscriptSegment
from app.modules.transcripts.speakers import Speaker, Speakers
from app.modules.transcripts.timing import retime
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


class TranscriptNotReady(AppError):
    status, code = 409, "transcript_not_ready"
    message = "This transcript is not ready yet."


class SegmentNotFound(AppError):
    status, code = 404, "segment_not_found"
    message = "This paragraph no longer exists."


class SegmentChanged(AppError):
    status, code = 409, "segment_changed"
    message = "This paragraph was changed somewhere else in the meantime."


class SpeakerNotFound(AppError):
    status, code = 404, "speaker_not_found"
    message = "This speaker no longer exists."


class SpeakersChanged(AppError):
    status, code = 409, "speakers_changed"
    message = "The speakers were changed somewhere else in the meantime."


class SpeakerNameTaken(AppError):
    status, code = 422, "speaker_name_taken"
    message = "Another speaker already has this name."


class TooManyDownloads(AppError):
    status, code = 503, "too_many_downloads"
    message = "Many files are being prepared right now. Please try again in a moment."


# Writing a long file keeps the processor busy, which slows every other request down.
_writing = BoundedSemaphore(2)
_WAIT_SECONDS = 5  # the frontend gives up after 10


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


def change_text(
    db: Session, owner_id: UUID, file_id: UUID, segment_id: UUID, text: str, version: int
) -> TranscriptSegment:
    """Correct one paragraph. Safe to repeat if the answer got lost."""
    segment = repository.lock_segment(db, owner_id, file_id, segment_id)
    if segment is None:
        raise SegmentNotFound
    text = " ".join(text.replace("\x00", "").split())  # the database cannot store that one
    if text != segment.current_text:
        if version != segment.version:
            raise SegmentChanged
        if text == segment.text:
            segment.edited_text = segment.edited_words = None
        else:
            segment.edited_text = text
            segment.edited_words = retime(
                segment.words, segment.start_seconds, segment.end_seconds, text
            )
        segment.version += 1
        db.flush()
        db.refresh(segment)
    db.expunge(segment)
    db.commit()
    return segment


def speakers_of(transcription: Transcription, numbers: Collection[int]) -> Speakers:
    names = transcription.speaker_names
    items = [Speaker(number, names.get(str(number))) for number in sorted(set(numbers))]
    return Speakers(transcription.speakers_version, items)


def rename_speakers(
    db: Session, owner_id: UUID, file_id: UUID, names: Mapping[int, str | None], version: int
) -> Speakers:
    """Name speakers, or take their names away. Safe to repeat if the answer got lost."""
    transcription = repository.lock_for_file(db, owner_id, file_id)
    if transcription is None:
        raise TranscriptionNotFound
    numbers = repository.list_speakers(db, transcription.id)
    if not names.keys() <= set(numbers):
        raise SpeakerNotFound
    before = speakers_of(transcription, numbers)
    after = before.renamed(names)
    if after == before:
        return before
    if version != before.version:
        raise SpeakersChanged
    if after.has_name_twice():
        raise SpeakerNameTaken
    transcription.speaker_names = {str(s.number): s.name for s in after.items if s.name}
    transcription.speakers_version += 1
    saved = speakers_of(transcription, numbers)
    db.commit()
    return saved


def restore_original(db: Session, owner_id: UUID, file_id: UUID) -> None:
    """Drop all corrections and names. Safe to repeat."""
    transcription = repository.lock_for_file(db, owner_id, file_id)
    if transcription is None:
        raise TranscriptionNotFound
    repository.remove_edits(db, transcription.id)
    if transcription.speaker_names:
        transcription.speaker_names = {}
        transcription.speakers_version += 1
    db.commit()


def create_document(
    db: Session,
    owner_id: UUID,
    file_id: UUID,
    format: DocumentFormat,
    *,
    speakers: bool,
    times: bool,
) -> tuple[str, bytes]:
    """Return the name and the content of a file to download."""
    transcription, segments = read(db, owner_id, file_id)
    if transcription.status != TranscriptionStatus.TRANSCRIBED:
        raise TranscriptNotReady
    file = find_file(db, owner_id, file_id)
    if file.uploaded_at is None:
        raise RuntimeError("A transcribed file has no upload time")
    labels = speakers_of(transcription, [segment.speaker for segment in segments]).labels()
    transcript = Transcript(
        title=file.title,
        recorded=describe_recording(file.uploaded_at, file.duration_seconds or 0),
        is_test=transcription.engine == "fake",
        passages=[
            Passage(labels[s.speaker], s.start_seconds, s.current_text)
            for s in segments
            if s.current_text  # the user can empty a paragraph to leave it out
        ],
    )
    db.rollback()  # gives the database connection back: writing a long file takes seconds
    if not _writing.acquire(timeout=_WAIT_SECONDS):
        raise TooManyDownloads
    try:
        content = write(transcript, format, speakers=speakers, times=times)
    finally:
        _writing.release()
    return f"{_file_name(transcript.title)}.{format}", content


def _file_name(title: str) -> str:
    """The title without the recording's own ending, and without what Windows does not allow."""
    name = re.sub(r"\.(mp3|wav|m4a|flac|ogg|mp4|mov|webm)$", "", title, flags=re.IGNORECASE)
    return re.sub(r'[\\/:*?"<>|]', "-", name).strip(" .")[:150] or "Transcript"
