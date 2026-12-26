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

    speaker: Annotated[int, Field(description="1, 2, 3 in the order they first speak")]
    text: str
    start_seconds: float
    end_seconds: float
    words: list[WordResponse]


class TranscriptionResponse(TranscriptionStatusResponse):
    is_test: Annotated[bool, Field(description="Made up by the test engine")]
    segments: Annotated[list[SegmentResponse], Field(description="Empty until transcribed")]
