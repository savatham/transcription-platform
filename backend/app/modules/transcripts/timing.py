"""Gives corrected text its word times back."""

from difflib import SequenceMatcher

from app.modules.transcripts.models import TimedWord

# Less room than this for each added word, and the ball could not be seen on it.
_SHORTEST_SECONDS = 0.05
_SECONDS_BEFORE_FIRST_WORD = 0.15
# Some 10 minutes of speech without a pause, corrected from the first word to the last.
_MOST_COMPARISONS = 1_500 * 1_500


def retime(original: list[TimedWord], start: float, end: float, text: str) -> list[TimedWord]:
    """Always compares with the original words, so the same text always gets the same times.

    That is why undoing a change needs no stored times, and why many small changes cannot slowly
    move the words away from the sound. `start` and `end` are those of the whole paragraph.
    """
    words = text.split()
    before, after = [_key(word["text"]) for word in original], [_key(word) for word in words]
    # Comparing takes long if a long text differs everywhere, so skip what is equal anyway.
    head = _count_equal(before, after)
    tail = _count_equal(before[head:][::-1], after[head:][::-1])
    end_before, end_after = len(before) - tail, len(after) - tail
    first, second = before[head:end_before], after[head:end_after]
    # The shortcut ignores frequent words, which could then lose their exact times.
    is_huge = len(first) * len(second) > _MOST_COMPARISONS
    matcher = SequenceMatcher(None, first, second, autojunk=is_huge)
    result = _rename(original[:head], words[:head])
    for _, i1, i2, j1, j2 in matcher.get_opcodes():
        old, new = original[head + i1 : head + i2], words[head + j1 : head + j2]
        if len(old) == len(new):
            result += _rename(old, new)
        elif old:
            result += _share(new, old[0]["start"], old[-1]["end"])
        else:
            result += _share(new, *_room(original, head + i1, len(new), start, end))
    return result + _rename(original[end_before:], words[end_after:])


def _key(word: str) -> str:
    """A word with other capitals or punctuation is still the same spoken word."""
    return "".join(c for c in word.casefold() if c.isalnum()) or word


def _rename(original: list[TimedWord], words: list[str]) -> list[TimedWord]:
    return [
        TimedWord(text=word, start=was["start"], end=was["end"])
        for word, was in zip(words, original, strict=True)
    ]


def _count_equal(first: list[str], second: list[str]) -> int:
    count = 0
    for one, other in zip(first, second, strict=False):
        if one != other:
            break
        count += 1
    return count


def _room(
    original: list[TimedWord], position: int, count: int, start: float, end: float
) -> tuple[float, float]:
    """The time for words added in front of the original word at that position."""
    before = original[position - 1] if position else None
    after = original[position] if position < len(original) else None
    low = before["end"] if before else start
    high = after["start"] if after else end
    if high - low >= count * _SHORTEST_SECONDS:
        return low, high
    if before:  # no pause: overlap with the second half of the word before
        high = max(high, before["start"])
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
