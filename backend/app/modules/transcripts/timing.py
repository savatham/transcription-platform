"""Works out when words were said that the engine did not hear."""

from collections.abc import Sequence
from itertools import groupby
from typing import TypedDict

from app.modules.transcripts.models import TimedWord

# Less room than this for each added word, and the ball could not be seen on it.
_SHORTEST_SECONDS = 0.05
_SECONDS_BEFORE_FIRST_WORD = 0.15


class SaidWord(TypedDict):
    text: str
    # None for words that the user added.
    start: float | None
    end: float | None


def fill_times(words: Sequence[SaidWord], start: float, end: float) -> list[TimedWord]:
    """Words with a time keep it. Added words share the pause they stand in.

    A word that was split into several arrives as words with the same time, which they share.
    `start` and `end` are used where no other word shows when something was said.
    """
    # The start as well as the end: of words that are said at once, one can be longer.
    runs = [list(run) for _, run in groupby(words, key=lambda word: (word["start"], word["end"]))]
    known = [
        TimedWord(text="", start=run[0]["start"], end=run[0]["end"])
        for run in runs
        if run[0]["start"] is not None and run[0]["end"] is not None
    ]
    result: list[TimedWord] = []
    passed = 0  # how many of the known times came before
    for run in runs:
        texts = [word["text"] for word in run]
        first, last = run[0]["start"], run[0]["end"]
        if first is None or last is None:
            result += _share(texts, *_room(known, passed, len(texts), start, end))
            continue
        passed += 1
        if len(run) == 1:
            result.append(TimedWord(text=texts[0], start=first, end=last))
        else:
            result += _share(texts, first, last)
    return result


def _room(
    known: list[TimedWord], position: int, count: int, start: float, end: float
) -> tuple[float, float]:
    """The time for words added in front of the known word at that position."""
    before = known[position - 1] if position else None
    after = known[position] if position < len(known) else None
    low = before["end"] if before else start
    high = after["start"] if after else end
    if high - low >= count * _SHORTEST_SECONDS:
        return low, high
    if before:  # no pause: overlap with the second half of the word before
        if high <= before["start"]:  # the words around it were moved
            high = before["end"]
        return (before["start"] + high) / 2, high
    return max(0.0, high - count * _SECONDS_BEFORE_FIRST_WORD), high


def _share(words: list[str], start: float, end: float) -> list[TimedWord]:
    """Longer words get more of the time."""
    letters = sum(len(word) for word in words)
    result: list[TimedWord] = []
    said = 0
    for word in words:
        first = start + (end - start) * said / letters
        said += len(word)
        last = start + (end - start) * said / letters
        result.append(TimedWord(text=word, start=round(first, 3), end=round(last, 3)))
    return result
