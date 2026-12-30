"""Runs in the worker: has a recording transcribed and stores the result."""

import logging
import time
from pathlib import Path
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.scratch import scratch_folder
from app.integrations.asr.base import AsrEngine, AsrResult, CannotTranscribe
from app.integrations.storage import Storage
from app.modules.minutes.service import give_back
from app.modules.transcripts import repository
from app.modules.transcripts.models import TimedWord, TranscriptionStatus, TranscriptSegment

JOB_KIND = "transcribe"

# The result is paid for, so a short database outage must not lose it.
SAVE_AGAIN_AFTER_SECONDS = (1, 5, 15, 30)

logger = logging.getLogger(__name__)


def transcribe(engine: Engine, storage: Storage, asr: AsrEngine, id: UUID) -> None:
    """Safe to repeat: a stored result is never replaced or asked for again."""
    with Session(engine) as db:
        found = repository.lock_unfinished(db, id)
        if found is None:
            return
        transcription, file = found
        key, seconds = file.prepared_key, file.duration_seconds
        if key is None or seconds is None:
            raise RuntimeError("A ready file has no prepared copy")
        transcription.status = TranscriptionStatus.PROCESSING
        db.commit()

    with scratch_folder() as folder:
        audio = Path(folder, "audio.m4a")
        storage.download(key, audio)
        try:
            result = asr.transcribe(audio, seconds)
        except CannotTranscribe as problem:
            _fail(engine, id, str(problem))
            return
    for wait in SAVE_AGAIN_AFTER_SECONDS:
        try:
            _save(engine, id, asr.name, result)
            return
        except OperationalError:
            logger.warning("Could not save the transcript, will try again")
            time.sleep(wait)
    _save(engine, id, asr.name, result)


def give_up(engine: Engine, id: UUID) -> None:
    _fail(engine, id, "Something went wrong on our side while transcribing this file.")


def remove(engine: Engine, file_id: UUID) -> None:
    """Delete the text of a file that its user has deleted. Safe to repeat."""
    with Session(engine) as db:
        waiting = repository.lock_queued(db, file_id)
        if waiting is not None:  # it never went to the engine, so it costs nothing
            give_back(db, waiting)
        repository.remove_for_file(db, file_id)
        db.commit()


def _save(engine: Engine, id: UUID, engine_name: str, result: AsrResult) -> None:
    with Session(engine) as db:
        found = repository.lock_unfinished(db, id)
        if found is None:  # deleted meanwhile
            return
        transcription, _ = found
        transcription.status = TranscriptionStatus.TRANSCRIBED
        transcription.engine, transcription.language = engine_name, result.language
        transcription.audio_seconds = result.audio_seconds
        segments = [
            TranscriptSegment(
                transcription_id=id,
                position=position,
                speaker=segment.speaker,
                text=segment.text,
                start_seconds=segment.start,
                end_seconds=segment.end,
                words=[
                    TimedWord(text=word.text, start=word.start, end=word.end)
                    for word in segment.words
                ],
            )
            for position, segment in enumerate(result.segments)
        ]
        repository.add_segments(db, segments)
        db.commit()
    logger.info("Transcribed", extra={"context": {"transcription_id": id}})


def _fail(engine: Engine, id: UUID, problem: str) -> None:
    with Session(engine) as db:
        found = repository.lock_unfinished(db, id)
        if found is None:
            return
        found[0].status, found[0].problem = TranscriptionStatus.FAILED, problem
        give_back(db, id)
        db.commit()
    logger.info("Transcription failed", extra={"context": {"transcription_id": id}})
