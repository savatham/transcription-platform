import base64
import re
import zlib
from datetime import UTC, datetime
from io import BytesIO

import pytest
from docx import Document
from reportlab.pdfbase.ttfonts import TTFont

from app.core.logging import describe_exception
from app.modules.transcripts import documents
from app.modules.transcripts.documents import (
    DocumentError,
    DocumentFormat,
    Passage,
    Transcript,
    describe_recording,
    write,
)

TALK = Transcript(
    title="Jörg & <Søren>",
    recorded="Uploaded December 26, 2026 · Length 1:05:09",
    is_test=False,
    passages=[
        Passage("Speaker 1", 0.4, "Hello & welcome."),
        Passage("Speaker 1", 9.9, "Tell me <more>."),
        Passage("Speaker 2", 3725, "Yes, about Málaga."),
    ],
)


def read(format: DocumentFormat, content: bytes) -> list[str]:
    """The lines a person sees when opening the file."""
    if format == "txt":
        return [line for line in content.decode().splitlines() if line]
    if format == "docx":
        return [paragraph.text for paragraph in Document(BytesIO(content)).paragraphs]
    # One line can be drawn in several pieces, for example where the style changes.
    lines = re.findall(r"BT .*?(?:T\*|ET)", "\n".join(pdf_pages(content)), re.DOTALL)
    return ["".join(re.findall(r"\((.*?)(?<!\\)\) Tj", line)) for line in lines]


def pdf_pages(content: bytes) -> list[str]:
    """What is drawn on each page. ReportLab leaves plain letters readable in there."""
    streams = re.findall(rb"/ASCII85Decode.*?stream\r?\n(.*?)endstream", content, re.DOTALL)
    pages = [zlib.decompress(base64.a85decode(s.strip().removesuffix(b"~>"))) for s in streams]
    return [page.decode("latin-1") for page in pages if b" Tj" in page]


@pytest.mark.parametrize("format", ["txt", "docx"])
@pytest.mark.parametrize(
    ("speakers", "times", "body"),
    [
        (
            True,
            True,
            [
                *("Speaker 1  0:00", "Hello & welcome."),
                *("Speaker 1  0:09", "Tell me <more>."),
                *("Speaker 2  1:02:05", "Yes, about Málaga."),
            ],
        ),
        (
            True,
            False,
            [
                *("Speaker 1", "Hello & welcome.", "Tell me <more>."),
                *("Speaker 2", "Yes, about Málaga."),
            ],
        ),
        (
            False,
            True,
            [
                *("0:00", "Hello & welcome."),
                *("0:09", "Tell me <more>."),
                *("1:02:05", "Yes, about Málaga."),
            ],
        ),
        (False, False, ["Hello & welcome.", "Tell me <more>.", "Yes, about Málaga."]),
    ],
)
def test_speakers_and_times_can_be_left_out(
    format: DocumentFormat, speakers: bool, times: bool, body: list[str]
) -> None:
    lines = read(format, write(TALK, format, speakers=speakers, times=times))

    assert lines == [TALK.title, TALK.recorded, *body]


def test_a_pdf_shows_the_text_and_numbers_its_pages() -> None:
    long = Transcript("Long talk", TALK.recorded, False, TALK.passages * 40)

    content = write(long, "pdf", speakers=True, times=True)

    pages = pdf_pages(content)
    assert len(pages) > 3
    for number, page in enumerate(pages, start=1):
        assert f"({number}) Tj" in page
    everything = " ".join(read("pdf", content))
    assert everything.count("Hello & welcome.") == 40
    assert everything.count("Tell me <more>.") == 40
    assert everything.count("Speaker 2") == 40
    plain = read("pdf", write(long, "pdf", speakers=False, times=False))
    assert "Speaker" not in " ".join(plain)


@pytest.mark.parametrize("format", ["txt", "docx", "pdf"])
def test_a_test_transcript_says_so(format: DocumentFormat) -> None:
    made_up = Transcript("Talk", TALK.recorded, True, TALK.passages)

    assert "This text is made up." in " ".join(
        read(format, write(made_up, format, speakers=True, times=True))
    )
    assert "made up" not in " ".join(read(format, write(TALK, format, speakers=True, times=True)))


@pytest.mark.parametrize("format", ["txt", "docx", "pdf"])
def test_unusual_text_does_not_break_a_file(format: DocumentFormat) -> None:
    odd = [
        Passage("Speaker 1", 0, "a\x00b\x0bc\ufffe"),
        Passage("Tom & <b>Jerry\x00", 1, ""),
        Passage("Speaker 1", 2, "😀 日本 " + "x" * 500),
    ]

    content = write(
        Transcript("n" * 300, TALK.recorded, False, odd), format, speakers=True, times=True
    )

    everything = " ".join(read(format, content))
    assert "abc" in everything
    assert "Tom & <b>Jerry  0:01" in everything.replace("\xa0", " ")


@pytest.mark.parametrize("font", ["DejaVuSans", "DejaVuSans-Bold"])
def test_the_pdf_fonts_have_accented_letters(font: str) -> None:
    glyphs = TTFont(font, f"{documents._FONTS}/{font}.ttf").face.charToGlyph

    assert [c for c in "ÄÖÜßéèñçøåłžőşЖяΩ·’“”–€" if ord(c) not in glyphs] == []


def test_a_failure_does_not_quote_the_transcript(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object) -> bytes:
        raise ValueError("cannot draw: Hello & welcome.")

    monkeypatch.setattr(documents, "_write_pdf", fail)

    with pytest.raises(DocumentError) as caught:
        write(TALK, "pdf", speakers=True, times=True)

    logged = describe_exception(caught.value)
    assert "Writing a pdf file failed: ValueError" in logged
    assert "Hello" not in logged


def test_the_recording_is_described() -> None:
    uploaded = datetime(2026, 12, 6, 23, 30, tzinfo=UTC)

    assert describe_recording(uploaded, 33.4) == "Uploaded December 6, 2026 · Length 0:33"
