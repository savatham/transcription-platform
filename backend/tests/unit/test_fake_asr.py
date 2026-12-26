from pathlib import Path

import pytest

from app.integrations.asr.base import CannotTranscribe
from app.integrations.asr.fake import FakeAsrEngine


def test_the_words_fill_the_recording_in_order() -> None:
    result = FakeAsrEngine(delay_seconds=0).transcribe(Path("unused"), 60)

    words = [word for segment in result.segments for word in segment.words]
    assert words[0].start == 0
    assert 59 < words[-1].end <= 60
    assert all(word.start < word.end for word in words)
    assert all(a.end <= b.start for a, b in zip(words, words[1:], strict=False))
    assert {segment.speaker for segment in result.segments} == {1, 2}
    for segment in result.segments:
        assert segment.text == " ".join(word.text for word in segment.words)
        assert (segment.start, segment.end) == (segment.words[0].start, segment.words[-1].end)


def test_very_short_recordings_fail() -> None:
    with pytest.raises(CannotTranscribe):
        FakeAsrEngine(delay_seconds=0).transcribe(Path("unused"), 0.5)
