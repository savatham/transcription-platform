"""Damaged and crafted files, given to the real FFmpeg."""

import random
import subprocess
import sys
from pathlib import Path

import pytest

from app.integrations.audio import UnreadableAudio, make_compact_copy

# Prints the length of the copy, and the most memory in kilobytes that FFmpeg used.
MEASURE = """
import resource, sys
from pathlib import Path
from app.integrations.audio import make_compact_copy
seconds = make_compact_copy(Path(sys.argv[1]), "webm", Path(sys.argv[2]), 7200)
print(seconds, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
"""

# Three seconds of sound, beginning three seconds after the picture.
LATE_SOUND = ("-itsoffset", "3", "-f", "lavfi", "-i", "sine=duration=3")


def record(path: Path, *arguments: str) -> None:
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", *arguments, "-y", str(path)]
    subprocess.run(command, check=True)  # noqa: S603


def test_a_file_cannot_make_ffmpeg_read_other_files(tmp_path: Path) -> None:
    """A list of other files, dressed up as an MP3."""
    record(tmp_path / "secret.wav", "sine=duration=2")
    source = tmp_path / "original"
    source.write_bytes(b"ID3\x04\0\0\0\0\0\0ffconcat version 1.0\nfile secret.wav\n")

    with pytest.raises(UnreadableAudio):
        make_compact_copy(source, "mp3", tmp_path / "copy", 60)


def test_a_mostly_destroyed_recording_is_refused(tmp_path: Path) -> None:
    source = tmp_path / "talk.mp3"
    record(source, "sine=duration=60")
    content = source.read_bytes()
    noise = random.Random(1).randbytes(len(content) * 9 // 10)  # noqa: S311
    source.write_bytes(content[: len(content) // 10] + noise)

    with pytest.raises(UnreadableAudio):
        make_compact_copy(source, "mp3", tmp_path / "copy", 3600)


def test_a_huge_gap_does_not_take_huge_memory(tmp_path: Path) -> None:
    """Two seconds of sound, the second one claiming to start an hour later."""
    source = tmp_path / "gap.webm"
    record(source, "sine=duration=2", "-af", "asetpts=PTS+gt(T\\,1)*3600/TB", "-c:a", "libopus")
    assert source.stat().st_size < 100_000

    # In a small process of its own: Linux counts the memory of the process that starts FFmpeg too,
    # and by now the one that runs all the tests can be larger than the limit.
    command = [sys.executable, "-c", MEASURE, str(source), str(tmp_path / "copy")]
    seconds, used_kilobytes = subprocess.check_output(command, text=True).split()  # noqa: S603

    assert float(seconds) < 70
    assert int(used_kilobytes) < 300_000


def test_a_full_disk_is_not_blamed_on_the_file(tmp_path: Path) -> None:
    source = tmp_path / "talk.mp3"
    record(source, "sine=duration=2")

    with pytest.raises(RuntimeError):
        make_compact_copy(source, "mp3", Path("/dev/full"), 60)


def test_sound_that_starts_late_stays_late(tmp_path: Path) -> None:
    """The transcript is timed to the copy, but people watch the original video."""
    source, copy = tmp_path / "talk.mp4", tmp_path / "copy"
    record(source, "testsrc=duration=6:size=64x64:rate=5", *LATE_SOUND)

    make_compact_copy(source, "mp4", copy, 60)

    command = ["ffmpeg", "-i", str(copy), "-af", "silencedetect=d=1", "-f", "null", "-"]
    found = subprocess.run(command, capture_output=True, text=True, check=True).stderr  # noqa: S603
    silence_ends = float(found.split("silence_end: ")[1].split()[0])
    assert silence_ends == pytest.approx(3, abs=0.1)
