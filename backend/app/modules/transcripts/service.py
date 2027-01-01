"""Rules for starting and reading transcriptions."""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from threading import BoundedSemaphore
from typing import NoReturn
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.jobs.service import enqueue, is_unfinished
from app.modules.media.access import Access
from app.modules.media.history import record_text_change
from app.modules.media.models import FileEventAction, FileStatus
from app.modules.media.service import NotAllowed, find_file, lock_file
from app.modules.minutes.service import charge
from app.modules.transcripts import editing, repository
from app.modules.transcripts.documents import (
    DocumentFormat,
    Passage,
    Transcript,
    describe_recording,
    write,
)
from app.modules.transcripts.editing import (
    MOST_SPEAKERS,
    Change,
    CurrentParagraph,
    Removal,
    Saved,
    TooManySpeakers,
    current_text,
)
from app.modules.transcripts.models import Transcription, TranscriptionStatus
from app.modules.transcripts.speakers import Speaker, Speakers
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


class SpeakersChanged(AppError):
    status, code = 409, "speakers_changed"
    message = "The speakers were changed somewhere else in the meantime."


class SpeakerNameTaken(AppError):
    status, code = 422, "speaker_name_taken"
    message = "Another speaker already has this name."


class TooManyDownloads(AppError):
    status, code = 503, "too_many_downloads"
    message = "Many files are being prepared right now. Please try again in a moment."


@dataclass(frozen=True)
class CurrentTranscript:
    transcription: Transcription
    paragraphs: list[CurrentParagraph]
    speakers: Speakers
    is_edited: bool


# Writing a long file keeps the processor busy, which slows every other request down.
_writing = BoundedSemaphore(2)
_WAIT_SECONDS = 5  # the frontend gives up after 10


def start(db: Session, settings: Settings, owner_id: UUID, file_id: UUID) -> Transcription:
    """Start, or try again after a failure, and take the minutes. Repeating it changes nothing."""
    # The lock makes a second request wait until the first one has been saved.
    file = lock_file(db, owner_id, file_id, Access.OWNER)
    if file.status != FileStatus.READY or file.duration_seconds is None:
        raise FileNotReady
    transcription = repository.find_for_file(db, owner_id, file_id, Access.OWNER)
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
    charge(
        db,
        settings,
        owner_id,
        transcription_id=transcription.id,
        file_id=file_id,
        seconds=file.duration_seconds,
    )
    enqueue(db, JOB_KIND, transcription.id)
    db.flush()
    db.refresh(transcription)
    db.expunge(transcription)  # returned as saved, whatever the worker does next
    db.commit()
    return transcription


def list_for_files(db: Session, user_id: UUID, file_ids: list[UUID]) -> list[Transcription]:
    """Leaves out files without a transcription, and files that this user has no access to."""
    return repository.list_for_files(db, user_id, file_ids)


def read(
    db: Session, user_id: UUID, file_id: UUID, needed: Access = Access.VIEWER
) -> CurrentTranscript:
    transcription = repository.find_for_file(db, user_id, file_id, needed)
    if transcription is None:
        _refuse(db, user_id, file_id)
    paragraphs, has_changed_text = current_text(db, transcription)
    return CurrentTranscript(
        transcription,
        paragraphs,
        speakers_of(transcription, [paragraph.speaker for paragraph in paragraphs]),
        is_edited=has_changed_text or bool(transcription.speaker_names),
    )


def _lock(db: Session, user_id: UUID, file_id: UUID, needed: Access) -> Transcription:
    transcription = repository.lock_for_file(db, user_id, file_id, needed)
    # Asked again, because access may have been taken away while this was waiting for the lock.
    if transcription is None or not repository.find_for_file(db, user_id, file_id, needed):
        _refuse(db, user_id, file_id)
    return transcription


def _refuse(db: Session, user_id: UUID, file_id: UUID) -> NoReturn:
    """Someone who has no access at all must not learn that there is a transcript."""
    if repository.find_for_file(db, user_id, file_id, Access.VIEWER) is None:
        raise TranscriptionNotFound
    raise NotAllowed


def change_text(
    db: Session,
    user_id: UUID,
    file_id: UUID,
    changes: Sequence[Change],
    removals: Collection[Removal],
) -> Saved:
    """Correct, add and remove paragraphs. Safe to repeat if the answer got lost."""
    # Locked, so that changes from several tabs are made one after the other.
    transcription = _lock(db, user_id, file_id, Access.EDITOR)
    if transcription.status != TranscriptionStatus.TRANSCRIBED:
        raise TranscriptNotReady
    before = transcription.text_version
    saved = editing.save(db, transcription, user_id, changes, removals)
    if saved.text_version != before:
        record_text_change(db, user_id, file_id, FileEventAction.TEXT_CHANGED)
    db.commit()
    return saved


def speakers_of(transcription: Transcription, numbers: Collection[int]) -> Speakers:
    """Those who speak, and those with a name, who can still be chosen for a paragraph."""
    names = {int(number): name for number, name in transcription.speaker_names.items()}
    items = [Speaker(number, names.get(number)) for number in sorted({*numbers, *names})]
    return Speakers(transcription.speakers_version, items)


def rename_speakers(
    db: Session, user_id: UUID, file_id: UUID, names: Mapping[int, str | None], version: int
) -> Speakers:
    """Name speakers, or take their names away. Safe to repeat if the answer got lost."""
    transcription = _lock(db, user_id, file_id, Access.EDITOR)
    # Someone who was just added may not be in the saved text yet.
    paragraphs, _ = current_text(db, transcription)
    speaking = {paragraph.speaker for paragraph in paragraphs}
    numbers = {*names, *speaking}
    before = speakers_of(transcription, numbers)
    after = before.renamed(names)
    if after == before:
        return before
    known = speakers_of(transcription, speaking).items
    if len(before.items) > max(MOST_SPEAKERS, len(known)):
        raise TooManySpeakers
    if version != before.version:
        raise SpeakersChanged
    if after.has_name_twice():
        raise SpeakerNameTaken
    transcription.speaker_names = {str(s.number): s.name for s in after.items if s.name}
    transcription.speakers_version += 1
    saved = speakers_of(transcription, numbers)
    record_text_change(db, user_id, file_id, FileEventAction.SPEAKERS_NAMED)
    db.commit()
    return saved


def restore_original(db: Session, owner_id: UUID, file_id: UUID) -> None:
    """Drop all corrections and names. Safe to repeat."""
    transcription = _lock(db, owner_id, file_id, Access.OWNER)
    if repository.has_paragraphs(db, transcription.id) or transcription.speaker_names:
        record_text_change(db, owner_id, file_id, FileEventAction.RESTORED)
    repository.remove_paragraphs(db, transcription.id)
    # Also if there was nothing to remove: a first correction may still be on its way.
    transcription.text_version += 1
    if transcription.speaker_names:
        transcription.speaker_names = {}
        transcription.speakers_version += 1
    db.commit()


def create_document(
    db: Session,
    user_id: UUID,
    file_id: UUID,
    format: DocumentFormat,
    *,
    speakers: bool,
    times: bool,
) -> tuple[str, bytes]:
    """Return the name and the content of a file to download."""
    current = read(db, user_id, file_id, Access.EDITOR)
    transcription = current.transcription
    if transcription.status != TranscriptionStatus.TRANSCRIBED:
        raise TranscriptNotReady
    file = find_file(db, user_id, file_id, Access.EDITOR)
    if file.uploaded_at is None:
        raise RuntimeError("A transcribed file has no upload time")
    labels = current.speakers.labels()
    transcript = Transcript(
        title=file.title,
        recorded=describe_recording(file.uploaded_at, file.duration_seconds or 0),
        is_test=transcription.engine == "fake",
        passages=[
            Passage(labels[paragraph.speaker], paragraph.start_seconds, paragraph.text)
            for paragraph in current.paragraphs
            if paragraph.text  # the user can empty a paragraph to leave it out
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
