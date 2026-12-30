from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field

from app.core.config import FileType
from app.core.text import complete_text
from app.modules.minutes.rounding import minutes_for


class UploadRules(BaseModel):
    max_bytes: int
    max_seconds: int
    file_types: list[FileType]


class UploadRequest(BaseModel):
    filename: Annotated[str, Field(min_length=1, max_length=255), AfterValidator(complete_text)]
    size_bytes: Annotated[int, Field(ge=1)]


class UploadResponse(BaseModel):
    """Send the file to `upload_url` with PUT and exactly these headers, then finish the upload."""

    id: UUID
    upload_url: str
    upload_headers: dict[str, str]


class FileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: Annotated[int, Field(description="1, 2, 3 and so on for each user")]
    title: str
    original_filename: str
    size_bytes: int
    uploaded_at: datetime
    status: Literal["checking", "ready", "refused"]
    problem: Annotated[str | None, Field(description="Why it was refused, for the user")]
    duration_seconds: Annotated[float | None, Field(description="Known once the file is ready")]

    @computed_field(description="What transcribing it costs. Known once the file is ready")  # type: ignore[prop-decorator]
    @property
    def transcription_minutes(self) -> int | None:
        return None if self.duration_seconds is None else minutes_for(self.duration_seconds)


class FileList(BaseModel):
    items: list[FileResponse]
    total: int


class RenameRequest(BaseModel):
    title: Annotated[str, Field(max_length=255), AfterValidator(complete_text)]


class FileLinksResponse(BaseModel):
    """Null unless the file is ready. The links work for a few hours."""

    model_config = ConfigDict(from_attributes=True)

    sound_url: Annotated[str | None, Field(description="The compact copy, for any browser")]
    video_url: Annotated[
        str | None, Field(description="The original, if it is a video. Not every browser plays all")
    ]
    download_url: str | None
