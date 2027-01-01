from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
)

from app.core.config import FileType
from app.core.text import complete_text
from app.modules.media.access import Access
from app.modules.media.history import HistoryEntry
from app.modules.media.sharing import OpenedFile, Role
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


class _FileDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: Annotated[
        int | None, Field(description="1, 2, 3 and so on for each owner. Only for the owner")
    ]
    title: str
    original_filename: Annotated[str | None, Field(description="Only for the owner")]
    size_bytes: int
    uploaded_at: datetime
    status: Literal["checking", "ready", "refused"]
    problem: Annotated[str | None, Field(description="Why it was refused, for the user")]
    duration_seconds: Annotated[float | None, Field(description="Known once the file is ready")]

    @computed_field(description="What transcribing it costs. Known once the file is ready")  # type: ignore[prop-decorator]
    @property
    def transcription_minutes(self) -> int | None:
        return None if self.duration_seconds is None else minutes_for(self.duration_seconds)


class FileResponse(_FileDetails):
    access: Annotated[
        Literal["viewer", "editor", "owner"],
        Field(description="What you may do: read, also correct and download, or everything"),
    ]
    shared_by: Annotated[str | None, Field(description="The owner's email. Null if it is yours")]
    shared_until: Annotated[datetime | None, Field(description="Null if there is no end")]

    @classmethod
    def of(cls, opened: OpenedFile) -> Self:
        details = _FileDetails.model_validate(opened.file).model_dump()
        if opened.access is not Access.OWNER:
            # They would tell more than the owner sees when sharing: another name of the file, and
            # how many files there are.
            details["original_filename"] = details["number"] = None
        return cls(
            **details,
            access=opened.access.value,
            shared_by=opened.shared_by,
            shared_until=opened.shared_until,
        )


class FileList(BaseModel):
    items: list[FileResponse]
    total: int


class RenameRequest(BaseModel):
    title: Annotated[str, Field(max_length=255), AfterValidator(complete_text)]


class FileLinksResponse(BaseModel):
    """Null unless the file is ready. The links work for 10 minutes: ask again for more."""

    model_config = ConfigDict(from_attributes=True)

    sound_url: Annotated[str | None, Field(description="The compact copy, for any browser")]
    video_url: Annotated[
        str | None, Field(description="The original, if it is a video. Not every browser plays all")
    ]
    download_url: Annotated[str | None, Field(description="The original. Only for the owner")]


class ShareRequest(BaseModel):
    email: Annotated[str, Field(max_length=254)]
    role: Role
    expires_at: Annotated[AwareDatetime | None, Field(description="Null for no end")] = None


class ShareResponse(BaseModel):
    """Looks the same whether or not the address has an account."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    role: Role
    expires_at: datetime | None
    created_at: datetime


class ShareList(BaseModel):
    items: list[ShareResponse]


class FileEventResponse(BaseModel):
    """Text and speakers are listed at most once an hour for each person who changes them."""

    id: UUID
    action: Literal["shared", "changed", "removed", "text_changed", "speakers_named", "restored"]
    by: Annotated[str | None, Field(description="Their email. Null once that user is gone")]
    email: Annotated[str | None, Field(description="Who got or lost access. Null for the text")]
    role: Annotated[Role | None, Field(description="Null for the text")]
    expires_at: Annotated[datetime | None, Field(description="Null if there is no end")]
    created_at: datetime

    @classmethod
    def of(cls, entry: HistoryEntry) -> Self:
        event = entry.event
        return cls.model_validate(
            {
                "id": event.id,
                "action": event.action,
                "by": entry.by,
                "email": event.email,
                "role": event.role,
                "expires_at": event.expires_at,
                "created_at": event.created_at,
            }
        )


class FileHistory(BaseModel):
    items: list[FileEventResponse]
    total: int
