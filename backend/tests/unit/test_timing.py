import pytest

from app.modules.transcripts.models import TimedWord
from app.modules.transcripts.timing import SaidWord, fill_times

# There is a pause between "met" and "on", and none anywhere else.
TIMES = {"We": (1.0, 1.2), "met": (1.2, 1.6), "on": (2.6, 2.8), "Monday.": (2.8, 3.4)}


def said(text: str) -> list[SaidWord]:
    """Words that are not in TIMES were added. A word in two parts is written as `Mon|day.`."""
    result = []
    for word in text.split():
        start, end = TIMES.get(word.replace("|", ""), (None, None))
        result += [SaidWord(text=part, start=start, end=end) for part in word.split("|")]
    return result


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("We met on Monday.", {}),
        ("met on", {}),
        ("", {}),
        # added, sharing a pause by their length
        ("We met you two on Monday.", {"you": (1.6, 2.1), "two": (2.1, 2.6)}),
        ("We met a dog on Monday.", {"a": (1.6, 1.85), "dog": (1.85, 2.6)}),
        # added without a pause, overlapping the word before
        ("We all met on Monday.", {"all": (1.1, 1.2)}),
        ("We met on Monday. Yes.", {"Yes.": (3.1, 3.4)}),
        ("So We met on Monday.", {"So": (0.85, 1)}),
        # in the place of a word that was deleted
        ("We met on Tuesday", {"Tuesday": (2.8, 3.4)}),
        # one word made into two
        ("We met on Mon|day.", {"Mon": (2.8, 3.057), "day.": (3.057, 3.4)}),
        # everything typed anew
        ("ab cd", {"ab": (1, 2.2), "cd": (2.2, 3.4)}),
        # moved in front of what was said before it
        ("on We and met", {"and": (1.1, 1.2)}),
        ("Monday. and met", {"and": (3.1, 3.4)}),
    ],
)
def test_added_words_get_a_time(text: str, expected: dict[str, tuple[float, float]]) -> None:
    result = fill_times(said(text), 1, 3.4)

    assert [word["text"] for word in result] == text.replace("|", " ").split()
    for word in result:
        wanted = expected.get(word["text"]) or TIMES[word["text"]]
        assert (word["start"], word["end"]) == pytest.approx(wanted, abs=0.001)


def test_every_added_word_has_a_moment_of_its_own() -> None:
    no = [SaidWord(text="no", start=start, end=start + 0.4) for start in (0.5, 0.9, 1.3)]
    new = [SaidWord(text=text, start=None, end=None) for text in ("really", "and")]

    result = fill_times([no[0], no[1], new[0], no[2], new[1]], 0.5, 1.7)

    starts = [word["start"] for word in result]
    assert starts == sorted(set(starts))


def test_words_said_at_the_same_time_keep_their_own_times() -> None:
    words = [TimedWord(text="Yes.", start=1, end=1.5), TimedWord(text="No.", start=1, end=1.2)]

    assert fill_times([SaidWord(**word) for word in words], 0, 2) == words
