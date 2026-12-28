"""What the app expects of a speech-to-text engine. Each engine translates to and from this."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class CannotTranscribe(Exception):
    """Trying again would not help. The message is shown to the user."""


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Segment:
    """What one speaker says without a longer pause."""

    speaker: int  # 1, 2, 3 in the order they first speak
    text: str
    start: float
    end: float
    words: list[Word]


@dataclass(frozen=True)
class AsrResult:
    language: str
    segments: list[Segment]
    audio_seconds: float  # what the engine charges for


class AsrEngine(Protocol):
    name: str

    def transcribe(self, audio: Path, seconds: float) -> AsrResult:
        """Any error except CannotTranscribe counts as temporary."""
