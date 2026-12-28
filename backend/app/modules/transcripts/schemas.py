from typing import Annotated, Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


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
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: Annotated[int, Field(description="Send it along when saving a change")]
    is_edited: Annotated[bool, Field(description="Differs from what the engine heard")]
    speaker: Annotated[int, Field(description="1, 2, 3 in the order they first speak")]
    text: Annotated[str, Field(validation_alias=AliasChoices("current_text", "text"))]
    start_seconds: float
    end_seconds: float
    words: Annotated[
        list[WordResponse], Field(validation_alias=AliasChoices("current_words", "words"))
    ]


class SegmentChange(BaseModel):
    # Some 25 minutes of speech without a pause. Comparing longer texts would take too long.
    text: Annotated[str, Field(max_length=20_000, description="Empty to leave it out")]
    version: Annotated[int, Field(description="The version that was changed")]


class TranscriptionResponse(TranscriptionStatusResponse):
    is_test: Annotated[bool, Field(description="Made up by the test engine")]
    segments: Annotated[list[SegmentResponse], Field(description="Empty until transcribed")]
