"""Rules for correcting the text of a transcript."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.text import without_overrides
from app.modules.transcripts import repository
from app.modules.transcripts.models import (
    Paragraph,
    TimedWord,
    Transcription,
    TranscriptSegment,
)
from app.modules.transcripts.timing import SaidWord, fill_times


class TextChanged(AppError):
    status, code = 409, "text_changed"
    message = "This text was changed somewhere else in the meantime."


class TextTooLong(AppError):
    status, code = 422, "text_too_long"
    message = "This text has become too long to be saved. Please remove some of it."


class TooManySpeakers(AppError):
    status, code = 422, "too_many_speakers"
    message = "A text can have at most 50 speakers."


# For a whole transcript, so that whoever may edit it cannot make it too large to open. A recording
# of two hours has some 1,500 paragraphs, 150,000 characters and 25,000 words. The settings allow up
# to four hours, which has room as well.
_MOST_PARAGRAPHS = 5_000
_MOST_CHARACTERS = 500_000
_MOST_BYTES = 5_000_000  # with the times of the words
MOST_SPEAKERS = 50
# Only so many of those that were removed are remembered.
_MOST_REMOVED = 5_000


@dataclass(frozen=True)
class CurrentParagraph:
    id: UUID
    version: int
    speaker: int
    text: str
    start_seconds: float
    end_seconds: float
    words: list[TimedWord]


@dataclass(frozen=True)
class Change:
    """A paragraph as it should become."""

    id: UUID
    version: int | None  # the one that was changed, or None for a new paragraph
    after: UUID | None  # where to put it, if it is new or comes back
    speaker: int
    words: list[SaidWord]


@dataclass(frozen=True)
class Removal:
    id: UUID
    version: int


@dataclass(frozen=True)
class Saved:
    text_version: int
    changed: list[CurrentParagraph]
    removed: list[Removal]


def current_text(db: Session, transcription: Transcription) -> tuple[list[CurrentParagraph], bool]:
    """The paragraphs, and whether they were ever corrected."""
    if paragraphs := repository.list_paragraphs(db, transcription.id):
        return [_shown(paragraph) for paragraph in paragraphs], True
    segments = repository.list_segments(db, transcription.id)
    return [_shown(_copy(segment, transcription.text_version)) for segment in segments], False


def save(
    db: Session,
    transcription: Transcription,
    user_id: UUID,
    changes: Sequence[Change],
    removals: Collection[Removal],
) -> Saved:
    """Save everything or nothing. `transcription` is locked, and the caller commits.

    Safe to repeat: if everything already is as it should be, versions do not matter. That is what a
    browser sends again if it never got our answer.
    """
    rows = repository.list_paragraphs(db, transcription.id, removed=True, words=False)
    is_first = not rows
    if is_first:
        rows = [
            _copy(segment, transcription.text_version)
            for segment in repository.list_segments(db, transcription.id)
        ]
    known = {row.id: row for row in rows}
    changes = [_tidied(change) for change in changes]
    if not is_first:
        repository.load_words(db, transcription.id, [change.id for change in changes])

    wanted = [change for change in changes if not _is_done(known.get(change.id), change)]
    unwanted = [removal for removal in removals if not _is_gone(known.get(removal.id))]
    if wanted or unwanted:
        # Also of those that are already done: half of a change is not our own one coming again.
        versions = [(change.id, change.version) for change in changes]
        versions += [(removal.id, removal.version) for removal in removals if removal.id in known]
        for id, version_before in versions:
            row = known.get(id)
            if version_before != (row.version if row else None):
                raise TextChanged

        # Before the work, which takes long for a text that is much too large.
        count = sum(not row.is_removed for row in rows)
        count += sum(_is_gone(known.get(change.id)) for change in wanted)
        if count - len(unwanted) > _MOST_PARAGRAPHS:
            raise TextTooLong
        speakers_before = _count_speakers(transcription, rows)
        transcription.text_version += 1
        version = transcription.text_version
        index = 0  # where the last one went: the next one usually follows it
        for change in wanted:
            row = known.get(change.id)
            if row is None or row.is_removed:
                if row is None:
                    row = Paragraph(transcription_id=transcription.id, id=change.id)
                    known[row.id] = row
                else:
                    rows.remove(row)
                index = _find_place(rows, change.after, guess=index)
                start, end = _gap(rows, index)
                rows.insert(index, row)
            else:
                start, end = row.start_seconds, row.end_seconds
            row.words = fill_times(change.words, start, end)
            row.start_seconds = min((word["start"] for word in row.words), default=start)
            row.end_seconds = max((word["end"] for word in row.words), default=end)
            row.speaker, row.is_removed = change.speaker, False
            row.version, row.changed_by = version, user_id
        for removal in unwanted:
            row = known[removal.id]
            row.is_removed, row.version, row.changed_by = True, version, user_id
            row.words = []  # if it comes back, the browser sends them
        if all(row.is_removed for row in rows):
            raise TextChanged  # only possible if two tabs each removed what the other one kept
        # The engine may have heard more of them: that text can still be corrected.
        if _count_speakers(transcription, rows) > max(MOST_SPEAKERS, speakers_before):
            raise TooManySpeakers
        for position, row in enumerate(rows):
            row.position = position
        repository.add_paragraphs(db, rows)
        db.flush()
        _forget_oldest(db, rows)
        characters, size = repository.measure(db, transcription.id)
        if characters > _MOST_CHARACTERS or size > _MOST_BYTES:
            raise TextTooLong

    return Saved(
        transcription.text_version,
        changed=[_shown(known[change.id]) for change in changes],
        removed=[
            Removal(removal.id, known[removal.id].version)
            for removal in removals
            if removal.id in known
        ],
    )


def _copy(segment: TranscriptSegment, version: int) -> Paragraph:
    """What the engine heard, as a paragraph that nobody has changed yet."""
    words = segment.words
    if not words:  # an engine may leave the words out
        unknown = [SaidWord(text=word, start=None, end=None) for word in segment.text.split()]
        words = fill_times(unknown, segment.start_seconds, segment.end_seconds)
    return Paragraph(
        transcription_id=segment.transcription_id,
        id=segment.id,
        position=segment.position,
        speaker=segment.speaker,
        words=words,
        start_seconds=segment.start_seconds,
        end_seconds=segment.end_seconds,
        version=version,
        is_removed=False,
    )


def _shown(row: Paragraph) -> CurrentParagraph:
    return CurrentParagraph(
        id=row.id,
        version=row.version,
        speaker=row.speaker,
        text=" ".join(word["text"] for word in row.words),
        start_seconds=row.start_seconds,
        end_seconds=row.end_seconds,
        words=row.words,
    )


def _tidied(change: Change) -> Change:
    """Every word on its own, without what the database cannot store."""
    words = [
        SaidWord(
            text=text,
            start=word["start"],
            end=None if word["end"] is None else max(word["start"] or 0, word["end"]),
        )
        for word in change.words
        for text in without_overrides(word["text"].replace("\x00", "")).split()
    ]
    return Change(change.id, change.version, change.after, change.speaker, words)


def _is_done(row: Paragraph | None, change: Change) -> bool:
    if row is None or row.is_removed or row.speaker != change.speaker:
        return False
    return [word["text"] for word in row.words] == [word["text"] for word in change.words]


def _is_gone(row: Paragraph | None) -> bool:
    return row is None or row.is_removed


def _count_speakers(transcription: Transcription, rows: list[Paragraph]) -> int:
    """Those who speak, and those with a name."""
    speaking = {row.speaker for row in rows if not row.is_removed}
    return len(speaking.union(map(int, transcription.speaker_names)))


def _find_place(rows: list[Paragraph], after: UUID | None, guess: int) -> int:
    if after is None:
        return 0
    if guess < len(rows) and rows[guess].id == after:
        return guess + 1
    for index, row in enumerate(rows):
        if row.id == after:
            return index + 1
    raise TextChanged


def _gap(rows: list[Paragraph], index: int) -> tuple[float, float]:
    """The time between the paragraphs around this place."""
    before = next((rows[i] for i in range(index - 1, -1, -1) if not rows[i].is_removed), None)
    after = next((rows[i] for i in range(index, len(rows)) if not rows[i].is_removed), None)
    start = before.end_seconds if before else 0.0
    return start, max(start, after.start_seconds if after else start)


def _forget_oldest(db: Session, rows: list[Paragraph]) -> None:
    """If one of them comes back all the same, the browser adds it as a new one."""
    removed = sorted((row for row in rows if row.is_removed), key=lambda row: row.version)
    for row in removed[: max(0, len(removed) - _MOST_REMOVED)]:
        repository.remove_paragraph(db, row)
