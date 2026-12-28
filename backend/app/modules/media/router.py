from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.config import Settings, get_settings
from app.integrations.storage import Storage, get_storage
from app.modules.accounts.dependencies import CurrentUser, DbSession
from app.modules.media import service
from app.modules.media.models import MediaFile
from app.modules.media.schemas import (
    FileList,
    FileResponse,
    UploadRequest,
    UploadResponse,
    UploadRules,
)

router = APIRouter(prefix="/files", tags=["files"])

AppSettings = Annotated[Settings, Depends(get_settings)]
FileStorage = Annotated[Storage, Depends(get_storage)]


@router.get("/upload-rules", response_model=UploadRules, summary="What may be uploaded")
def upload_rules(settings: AppSettings) -> UploadRules:
    return UploadRules(max_bytes=settings.max_upload_bytes, file_types=settings.allowed_file_types)


@router.post(
    "",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start an upload; returns where to send the file",
)
def start_upload(
    body: UploadRequest,
    user: CurrentUser,
    db: DbSession,
    storage: FileStorage,
    settings: AppSettings,
) -> UploadResponse:
    id, link = service.start_upload(db, storage, settings, user.id, body.filename, body.size_bytes)
    return UploadResponse(id=id, upload_url=link.url, upload_headers=link.headers)


@router.post(
    "/{file_id}/finish",
    response_model=FileResponse,
    summary="Check the uploaded file and add it to the list",
)
def finish_upload(
    file_id: UUID, user: CurrentUser, db: DbSession, storage: FileStorage
) -> MediaFile:
    return service.finish_upload(db, storage, user.id, file_id)


@router.get("", response_model=FileList, summary="Your files, newest first")
def list_files(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> FileList:
    files, total = service.list_files(db, user.id, limit, offset)
    return FileList(items=[FileResponse.model_validate(file) for file in files], total=total)
