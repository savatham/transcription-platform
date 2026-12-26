"""Free stand-in for a real engine: the same made-up conversation for every recording."""

import time
from itertools import cycle
from pathlib import Path

from app.integrations.asr.base import AsrResult, CannotTranscribe, Segment, Word

_SECONDS_PER_WORD = 0.4
_SENTENCES = (
    (1, "This is a test transcript, not what was really said."),
    (2, "It lets us try every step without paying for a real one."),
    (1, "Each word has its own start and end time."),
    (2, "The words are spread evenly over the recording."),
)


class FakeAsrEngine:
    name = "fake"

    def __init__(self, delay_seconds: float = 2) -> None:
        # Long enough for a person to see that something is going on.
        self._delay_seconds = delay_seconds

    def transcribe(self, audio: Path, seconds: float) -> AsrResult:
        """Recordings under one second always fail, so that failures can be tried too."""
        time.sleep(self._delay_seconds)
        if seconds < 1:
            raise CannotTranscribe("This recording is too short to transcribe.")
        segments: list[Segment] = []
        start = 0.0
        for speaker, sentence in cycle(_SENTENCES):
            segment = _speak(speaker, sentence, start, seconds)
            if segment is None:
                break
            segments.append(segment)
            start = segment.end
        return AsrResult(language="en", segments=segments, audio_seconds=seconds)


def _speak(speaker: int, sentence: str, start: float, limit: float) -> Segment | None:
    """The part of the sentence that fits into the recording, if any."""
    words: list[Word] = []
    for text in sentence.split():
        end = round(start + _SECONDS_PER_WORD, 2)
        if end > limit:
            break
        words.append(Word(text, start, end))
        start = end
    if not words:
        return None
    text = " ".join(word.text for word in words)
    return Segment(speaker, text, words[0].start, words[-1].end, words)
