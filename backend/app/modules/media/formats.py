"""Recognises file types by their first bytes, because anyone can rename a file."""

from app.core.config import FileType

BYTES_NEEDED = 12

CONTENT_TYPES: dict[FileType, str] = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "m4a": "audio/mp4",
    "flac": "audio/flac",
    "ogg": "audio/ogg",
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "webm": "video/webm",
}

# What the first block of an MP4 or MOV file can be called. Old MOV files have no "ftyp".
_MP4_BLOCKS = (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip")


def find_type(filename: str, allowed: list[FileType]) -> FileType | None:
    _, dot, extension = filename.rpartition(".")
    return next((t for t in allowed if dot and t == extension.lower()), None)


def content_matches(file_type: FileType, start: bytes) -> bool:
    """Whether a file that starts with these bytes can be of this type. Not proof that it plays."""
    match file_type:
        case "mp3":
            # A tag, or straight into the sound: 11 set bits, then the number for "layer 3".
            sound = len(start) > 1 and start[0] == 0xFF and start[1] & 0xE6 == 0xE2
            return start.startswith(b"ID3") or sound
        case "wav":
            return start[:4] in (b"RIFF", b"RF64") and start[8:12] == b"WAVE"
        case "flac":
            return start.startswith(b"fLaC")
        case "ogg":
            return start.startswith(b"OggS")
        case "m4a" | "mp4" | "mov":
            return start[4:8] in _MP4_BLOCKS
        case "webm":
            return start.startswith(b"\x1a\x45\xdf\xa3")
