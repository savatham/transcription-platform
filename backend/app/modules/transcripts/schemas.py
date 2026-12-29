from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AliasChoices,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
)


class TranscriptionStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    file_id: Annotated[UUID, Field(validation_alias=AliasChoices("file_id", "media_file_id"))]
    status: Literal["queued", "processing", "transcribed", "failed"]
    problem: Annotated[str | None, Field(description="Why it failed, for the user")]


class TranscriptionStatusList(BaseModel):
    items: list[TranscriptionStatusResponse]


class WordResponse(BaseModel):
    text: str
    start: Annotated[float, Field(description="Seconds from the start of the recording")]
    end: float


class SegmentResponse(BaseModel):
    """A paragraph, as it was corrected."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: Annotated[int, Field(description="Send it along when saving a change")]
    speaker: Annotated[int, Field(description="1, 2, 3 in the order they first speak")]
    text: str
    start_seconds: float
    end_seconds: float
    words: list[WordResponse]


SpeakerNumber = Annotated[int, Field(ge=1, le=1_000)]
Seconds = Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]


class WordChange(BaseModel):
    text: str
    start: Annotated[Seconds | None, Field(description="Null for a word that was added")] = None
    end: Seconds | None = None


# Some 25 minutes of speech without a pause.
LONGEST_PARAGRAPH = 20_000


class SegmentChange(BaseModel):
    id: Annotated[UUID, Field(description="Chosen by the client for a new paragraph")]
    version: Annotated[
        int | None, Field(description="The version that was changed. Null for a new paragraph")
    ]
    after: Annotated[
        UUID | None,
        Field(description="The paragraph before it, for one that is new or comes back"),
    ] = None
    speaker: SpeakerNumber
    words: Annotated[list[WordChange], Field(description="Empty to leave the paragraph out")]

    @field_validator("words")
    @classmethod
    def _is_not_too_long(cls, words: list[WordChange]) -> list[WordChange]:
        if sum(len(word.text) + 1 for word in words) > LONGEST_PARAGRAPH + 1:
            raise ValueError("This paragraph is too long.")
        return words


class SegmentRemoval(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int


# More than twice as many as a recording of two hours has.
MOST_WORDS = 50_000


class TextChange(BaseModel):
    changed: Annotated[
        list[SegmentChange], Field(max_length=2_000, description="In the order of the text")
    ]
    removed: Annotated[list[SegmentRemoval], Field(max_length=10_000)]

    @field_validator("changed")
    @classmethod
    def _has_not_too_many_words(cls, changed: list[SegmentChange]) -> list[SegmentChange]:
        if sum(len(change.words) for change in changed) > MOST_WORDS:
            raise ValueError("Too many words at once.")
        return changed


TextVersion = Annotated[int, Field(description="Grows with every change to the text")]


class TextChangeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    text_version: TextVersion
    changed: Annotated[
        list[SegmentResponse], Field(description="With their new versions and all word times")
    ]
    removed: list[SegmentRemoval]


class SpeakerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    name: Annotated[str | None, Field(description="Null until the user gives them one")]


class SpeakersResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: Annotated[int, Field(description="Send it along when saving a change")]
    items: Annotated[list[SpeakerResponse], Field(description="Empty until transcribed")]


def _tidy(name: object) -> object:
    # The database cannot store the first one.
    return " ".join(name.replace("\x00", "").split()) if isinstance(name, str) else name


SpeakerName = Annotated[str, BeforeValidator(_tidy), Field(min_length=1, max_length=60)]


class SpeakersChange(BaseModel):
    names: Annotated[
        dict[SpeakerNumber, SpeakerName | None],
        Field(max_length=100, description="By speaker number. Null takes the name away"),
    ]
    version: Annotated[int, Field(description="The version that was changed")]


class TranscriptionResponse(TranscriptionStatusResponse):
    is_test: Annotated[bool, Field(description="Made up by the test engine")]
    is_edited: Annotated[bool, Field(description="The original text or speakers can be restored")]
    speakers: SpeakersResponse
    text_version: TextVersion
    segments: Annotated[list[SegmentResponse], Field(description="Empty until transcribed")]
