"""Turns a transcript into a text, Word or PDF file."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from typing import Literal
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Pt, RGBColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import registerFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate

DocumentFormat = Literal["txt", "docx", "pdf"]

CONTENT_TYPES: dict[DocumentFormat, str] = {
    "txt": "text/plain; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}

# The fonts that every PDF reader has lack many accented letters. Installed by the Dockerfile.
# These cover Latin, Greek and Cyrillic, but not Chinese, Japanese or Korean: those show as boxes.
_FONTS = "/usr/share/fonts/truetype/dejavu"
_GREY = "#565d6b"
_TEST_NOTICE = "Test transcript. This text is made up. It is not what was said."


@dataclass(frozen=True)
class Passage:
    speaker: str  # empty if nobody needs to be told apart
    start_seconds: float
    text: str


@dataclass(frozen=True)
class Transcript:
    title: str
    recorded: str  # a line about the recording: when it was uploaded and how long it is
    is_test: bool
    passages: list[Passage]


class DocumentError(Exception):
    """A file could not be written. The message never holds any of the text."""


def describe_recording(uploaded_at: datetime, seconds: float) -> str:
    day = uploaded_at.astimezone(UTC)
    return f"Uploaded {day:%B} {day.day}, {day.year} · Length {_clock_time(seconds)}"


def write(transcript: Transcript, format: DocumentFormat, *, speakers: bool, times: bool) -> bytes:
    writers: dict[DocumentFormat, Callable[[Transcript, list[_Block]], bytes]] = {
        "txt": _write_text,
        "docx": _write_word,
        "pdf": _write_pdf,
    }
    cleaned = Transcript(
        title=_printable(transcript.title),
        recorded=transcript.recorded,
        is_test=transcript.is_test,
        passages=transcript.passages,
    )
    blocks = list(_blocks(transcript.passages, speakers=speakers, times=times))
    try:
        return writers[format](cleaned, blocks)
    except Exception as error:
        # Their messages can quote the transcript, which must not reach the logs.
        raise DocumentError(f"Writing a {format} file failed: {type(error).__name__}") from None


@dataclass(frozen=True)
class _Block:
    speaker: str  # both can be empty
    time: str
    text: str


def _blocks(passages: list[Passage], *, speakers: bool, times: bool) -> Iterator[_Block]:
    before: str | None = None
    for passage in passages:
        # Without times, repeating the same name above every paragraph would only be noise.
        is_named = speakers and (times or passage.speaker != before)
        before = passage.speaker
        yield _Block(
            speaker=_printable(passage.speaker) if is_named else "",
            time=_clock_time(int(passage.start_seconds)) if times else "",
            text=_printable(passage.text),
        )


def _write_text(transcript: Transcript, blocks: list[_Block]) -> bytes:
    parts = [f"{transcript.title}\n{transcript.recorded}"]
    if transcript.is_test:
        parts.append(_TEST_NOTICE)
    for block in blocks:
        label = "  ".join(part for part in (block.speaker, block.time) if part)
        parts.append(f"{label}\n{block.text}" if label else block.text)
    return ("\n\n".join(parts) + "\n").encode()


def _write_word(transcript: Transcript, blocks: list[_Block]) -> bytes:
    document = Document()
    properties = document.core_properties
    properties.title, properties.author, properties.comments = transcript.title[:255], "", ""
    properties.created = properties.modified = datetime.now(UTC).replace(tzinfo=None)
    grey = RGBColor.from_string(_GREY[1:].upper())

    document.add_heading(transcript.title, level=0)
    document.add_paragraph().add_run(transcript.recorded).font.color.rgb = grey
    if transcript.is_test:
        document.add_paragraph().add_run(_TEST_NOTICE).bold = True
    for block in blocks:
        if block.speaker or block.time:
            label = document.add_paragraph()
            label.paragraph_format.keep_with_next = True
            label.paragraph_format.space_after = Pt(0)
            if block.speaker:
                label.add_run(block.speaker).bold = True
            if block.time:
                gap = "  " if block.speaker else ""
                label.add_run(gap + block.time).font.color.rgb = grey
        document.add_paragraph(block.text)
    file = BytesIO()
    document.save(file)
    return file.getvalue()


def _write_pdf(transcript: Transcript, blocks: list[_Block]) -> bytes:
    registerFont(TTFont("Body", f"{_FONTS}/DejaVuSans.ttf"))
    registerFont(TTFont("Bold", f"{_FONTS}/DejaVuSans-Bold.ttf"))
    body = ParagraphStyle("body", fontName="Body", fontSize=10, leading=15, spaceAfter=9)
    title = ParagraphStyle("title", fontName="Bold", fontSize=18, leading=23, spaceAfter=4)
    label = ParagraphStyle("label", parent=body, spaceAfter=1, keepWithNext=1)
    # Not `wordWrap`: a long name without spaces must still fit on the page.
    title.splitLongWords = body.splitLongWords = 1

    grey = f'<font color="{_GREY}">'
    story = [
        Paragraph(escape(transcript.title), title),
        Paragraph(f"{grey}{escape(transcript.recorded)}</font>", body),
    ]
    if transcript.is_test:
        story.append(Paragraph(f'<font name="Bold">{_TEST_NOTICE}</font>', body))
    for block in blocks:
        names = [f'<font name="Bold">{escape(block.speaker)}</font>'] if block.speaker else []
        times = [f"{grey}{block.time}</font>"] if block.time else []
        if names or times:
            story.append(Paragraph("&nbsp;&nbsp;".join(names + times), label))
        story.append(Paragraph(escape(block.text), body))

    file = BytesIO()
    margins = dict.fromkeys(("leftMargin", "rightMargin", "topMargin", "bottomMargin"), 22 * mm)
    document = SimpleDocTemplate(file, pagesize=A4, title=transcript.title, author="", **margins)
    document.build(story, onFirstPage=_number_page, onLaterPages=_number_page)
    return file.getvalue()


def _number_page(canvas: Canvas, document: SimpleDocTemplate) -> None:
    canvas.setFont("Body", 8)
    canvas.drawCentredString(A4[0] / 2, 12 * mm, str(document.page))


def _clock_time(seconds: float) -> str:
    """The same as on screen, for example "0:33" or "1:05:09"."""
    minutes, rest = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{rest:02}" if hours else f"{minutes}:{rest:02}"


def _printable(text: str) -> str:
    """Without characters that a Word file must not contain."""
    return "".join(
        c
        for c in text
        if c in "\t\n" or (" " <= c <= "\ud7ff") or ("\ue000" <= c <= "\ufffd") or c >= "\U00010000"
    )
