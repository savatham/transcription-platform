import pytest

from app.core.config import FileType
from app.modules.media.formats import content_matches

REAL: list[tuple[FileType, bytes]] = [
    ("mp3", b"ID3\x04\x00\x00\x00\x00\x00\x00\x00\x00"),
    ("mp3", b"\xff\xfb\x90\x64\x00\x00\x00\x00\x00\x00\x00\x00"),
    ("wav", b"RIFF\x24\x08\x00\x00WAVE"),
    ("m4a", b"\x00\x00\x00\x1cftypM4A "),
    ("flac", b"fLaC\x00\x00\x00\x22\x10\x00\x10\x00"),
    ("ogg", b"OggS\x00\x02\x00\x00\x00\x00\x00\x00"),
    ("mp4", b"\x00\x00\x00\x20ftypisom"),
    ("mov", b"\x00\x00\x00\x08wide\x00\x00\x00\x00"),
    ("webm", b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01\x42\xf7\x81"),
]


@pytest.mark.parametrize(("file_type", "start"), REAL)
def test_real_files_are_recognised(file_type: FileType, start: bytes) -> None:
    assert content_matches(file_type, start)


@pytest.mark.parametrize("file_type", [file_type for file_type, _ in REAL])
@pytest.mark.parametrize(
    "start",
    [
        b"",
        b"plain text, ",
        "text".encode("utf-16"),  # begins almost like an MP3
        b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00",  # a Windows program
        b"RIFF\x24\x08\x00\x00AVI ",
    ],
)
def test_other_content_is_not(file_type: FileType, start: bytes) -> None:
    assert not content_matches(file_type, start)


def test_one_type_does_not_pass_for_another() -> None:
    same_container = {"m4a", "mp4", "mov"}
    for real_type, start in REAL:
        accepted = {file_type for file_type, _ in REAL if content_matches(file_type, start)}
        assert accepted == (same_container if real_type in same_container else {real_type})
