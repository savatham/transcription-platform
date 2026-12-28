import pytest

from app.modules.transcripts.models import TimedWord
from app.modules.transcripts.timing import retime


def timed(*words: tuple[str, float, float]) -> list[TimedWord]:
    return [TimedWord(text=text, start=start, end=end) for text, start, end in words]


# There is a pause between "met" and "on", and none anywhere else.
SAID = timed(("We", 1, 1.2), ("met", 1.2, 1.6), ("on", 2.6, 2.8), ("Monday.", 2.8, 3.4))
WE, MET, ON, MONDAY = SAID


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("We met on Monday.", SAID),
        # corrected
        ("We met on Tuesday.", [WE, MET, ON, *timed(("Tuesday.", 2.8, 3.4))]),
        ("He sat on Monday.", [*timed(("He", 1, 1.2), ("sat", 1.2, 1.6)), ON, MONDAY]),
        # removed
        ("met on", [MET, ON]),
        ("", []),
        # added, sharing a pause by their length
        (
            "We met you two on Monday.",
            [WE, MET, *timed(("you", 1.6, 2.1), ("two", 2.1, 2.6)), ON, MONDAY],
        ),
        (
            "We met a dog on Monday.",
            [WE, MET, *timed(("a", 1.6, 1.85), ("dog", 1.85, 2.6)), ON, MONDAY],
        ),
        # added without a pause, overlapping the word before
        ("We all met on Monday.", [WE, *timed(("all", 1.1, 1.2)), MET, ON, MONDAY]),
        ("We met on Monday. Yes.", [*SAID, *timed(("Yes.", 3.1, 3.4))]),
        ("So We met on Monday.", [*timed(("So", 0.85, 1)), *SAID]),
        # split and joined
        ("We met on Mon day.", [WE, MET, ON, *timed(("Mon", 2.8, 3.057), ("day.", 3.057, 3.4))]),
        ("Wemet on Monday.", [*timed(("Wemet", 1, 1.6)), ON, MONDAY]),
        # several changes at once, and punctuation
        (
            "He met on this Monday",
            [*timed(("He", 1, 1.2)), MET, ON, *timed(("this", 2.7, 2.8), ("Monday", 2.8, 3.4))],
        ),
    ],
)
def test_words_get_their_times_back(text: str, expected: list[TimedWord]) -> None:
    result = retime(SAID, 1, 3.4, text)

    assert [word["text"] for word in result] == text.split()
    for word, wanted in zip(result, expected, strict=True):
        assert word["text"] == wanted["text"]
        assert (word["start"], word["end"]) == pytest.approx(
            (wanted["start"], wanted["end"]), abs=0.001
        )


def test_every_added_word_has_a_moment_of_its_own() -> None:
    said = timed(("no", 0.5, 0.9), ("no", 0.9, 1.3), ("no", 1.3, 1.7))

    result = retime(said, 0.5, 1.7, "no no really no and no")

    starts = [word["start"] for word in result]
    assert starts == sorted(set(starts))


def test_text_without_word_times_is_spread_over_its_paragraph() -> None:
    assert retime([], 4, 6, "ab cd") == timed(("ab", 4, 5), ("cd", 5, 6))


def test_frequent_words_keep_their_times_in_a_long_paragraph() -> None:
    said = timed(*((f"old{i}" if i % 2 else "the", i, i + 1) for i in range(600)))
    text = " ".join(f"new{i} more{i}" if i % 2 else "the" for i in range(600))

    result = retime(said, 0, 600, text)

    assert [word["start"] for word in result if word["text"] == "the"] == list(range(0, 600, 2))
