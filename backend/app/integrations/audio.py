"""Reads audio and video files with FFmpeg, which runs as a separate program."""

import json
import subprocess
from pathlib import Path

from app.core.config import FileType

# FFmpeg needs about 2% of a recording's length, more on a busy machine. If it takes far longer, the
# file is broken.
MINIMUM_TIMEOUT_SECONDS = 120
LONGEST_GAP_SECONDS = 60

# Failures of the machine, not of the file.
_MACHINE_PROBLEMS = (
    "No space left on device",
    "Cannot allocate memory",
    "Input/output error",
    "Resource temporarily unavailable",
)

# Named explicitly, so FFmpeg never guesses. Otherwise a crafted file could pass as a playlist and
# make it read other files.
_FORMATS: dict[FileType, str] = {
    "mp3": "mp3",
    "wav": "wav",
    "m4a": "mov",
    "flac": "flac",
    "ogg": "ogg",
    "mp4": "mov",
    "mov": "mov",
    "webm": "matroska",
}


class UnreadableAudio(Exception):
    """The file is damaged, or not what it claims to be."""


class NoSound(Exception):
    """The file has no sound track."""


def make_compact_copy(source: Path, file_type: FileType, target: Path, max_seconds: float) -> float:
    """Write the sound of `source` to `target` as a small M4A file and return its real length.

    Stops after `max_seconds`. The length written in the original is ignored: it can be missing or
    wrong. Raises UnreadableAudio or NoSound; any other error is worth trying again.
    """
    timeout = max(MINIMUM_TIMEOUT_SECONDS, max_seconds / 5)
    # Only local files: the file being read cannot make FFmpeg contact other servers.
    read = ["-protocol_whitelist", "file", "-f", _FORMATS[file_type], "-i", str(source)]
    entries = "stream=codec_type:format=duration"
    details, _ = _run("ffprobe", ["-show_entries", entries, "-of", "json", *read], timeout)
    found = json.loads(details)
    if not any(stream.get("codec_type") == "audio" for stream in found.get("streams", [])):
        raise NoSound

    convert = [
        *("-nostdin", "-y"),
        # Longer gaps are cut. Filling them takes memory, and a tiny file can claim a huge gap.
        *("-dts_error_threshold", str(LONGEST_GAP_SECONDS)),
        *read,
        *("-map", "0:a:0", "-map_metadata", "-1", "-map_chapters", "-1"),
        # Fills gaps with silence, so times in the copy match times in the original.
        *("-af", "aresample=async=1:first_pts=0"),
        # Clear speech at about 30 MB an hour, in a format every browser can play and seek.
        *("-ac", "1", "-ar", "32000", "-c:a", "aac", "-b:a", "64k"),
        *("-t", str(max_seconds), "-movflags", "+faststart", "-f", "ipod", str(target)),
    ]
    _, complaints = _run("ffmpeg", convert, timeout)
    seconds = _length(
        _run("ffprobe", ["-show_entries", "format=duration", "-of", "json", str(target)], timeout)[
            0
        ]
    )
    # FFmpeg skips what it cannot read. A shortfall alone proves nothing, because the stated length
    # can be a wrong guess, but together with complaints it means that much of the file is lost.
    expected = min(_length(details), max_seconds)
    if seconds <= 0 or (complaints and seconds < expected * 0.8):
        raise UnreadableAudio
    return seconds


def _length(details: str) -> float:
    return float(json.loads(details).get("format", {}).get("duration", 0))


def _run(program: str, arguments: list[str], timeout: float) -> tuple[str, str]:
    """Return the output and the complaints. Never log complaints: they can quote the file."""
    try:
        result = subprocess.run(  # noqa: S603  # no shell, and the arguments are our own
            [program, "-v", "error", *arguments],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise UnreadableAudio from None
    # Below zero: it was killed, for example for using too much memory.
    if result.returncode < 0 or any(text in result.stderr for text in _MACHINE_PROBLEMS):
        raise RuntimeError(f"{program} could not finish, code {result.returncode}")
    if result.returncode > 0:
        raise UnreadableAudio
    return result.stdout, result.stderr
