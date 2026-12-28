"""Sends a small computer-made recording to the real Deepgram. Costs a fraction of a cent.

Run by hand:
docker compose --profile tools run --rm -e RUN_LIVE_ASR=1 backend-tools pytest -m live_asr
"""

import os
import subprocess
from pathlib import Path

import pytest

from app.core.config import Settings
from app.integrations.asr.deepgram import DeepgramEngine


@pytest.mark.live_asr
@pytest.mark.skipif(os.environ.get("RUN_LIVE_ASR") != "1", reason="calls the real Deepgram")
def test_deepgram_still_answers_as_expected(tmp_path: Path) -> None:
    speech = tmp_path / "speech.m4a"
    said = "The quick brown fox jumps over the lazy dog."
    subprocess.run(  # noqa: S603
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"flite=text='{said}':voice=slt"]  # noqa: S607
        + ["-ar", "32000", "-c:a", "aac", str(speech)],
        check=True,
    )

    result = DeepgramEngine(Settings()).transcribe(speech, 3)

    text = " ".join(segment.text for segment in result.segments).lower()
    assert "brown fox" in text
    assert "lazy dog" in text
    words = [word for segment in result.segments for word in segment.words]
    assert all(0 <= word.start <= word.end <= result.audio_seconds + 0.1 for word in words)
    assert {segment.speaker for segment in result.segments} == {1}
