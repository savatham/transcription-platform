from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.config import FileType
from app.core.text import complete_text


class UploadRules(BaseModel):
    max_bytes: int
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
    original_filename: str
    size_bytes: int
    uploaded_at: datetime


class FileList(BaseModel):
    items: list[FileResponse]
    total: int
