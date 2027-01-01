from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.config import Settings, get_settings
from app.integrations.storage import Storage, get_storage
from app.modules.accounts.dependencies import CurrentUser, DbSession
from app.modules.media import history, service, sharing
from app.modules.media.access import Access
from app.modules.media.models import FileShare, MediaFile
from app.modules.media.schemas import (
    FileEventResponse,
    FileHistory,
    FileLinksResponse,
    FileList,
    FileResponse,
    RenameRequest,
    ShareList,
    ShareRequest,
    ShareResponse,
    UploadRequest,
    UploadResponse,
    UploadRules,
)
from app.modules.media.sharing import OpenedFile

router = APIRouter(prefix="/files", tags=["files"])

AppSettings = Annotated[Settings, Depends(get_settings)]
FileStorage = Annotated[Storage, Depends(get_storage)]


@router.get("/upload-rules", response_model=UploadRules, summary="What may be uploaded")
def upload_rules(settings: AppSettings) -> UploadRules:
    return UploadRules(
        max_bytes=settings.max_upload_bytes,
        max_seconds=settings.max_audio_duration_seconds,
        file_types=settings.allowed_file_types,
    )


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
) -> FileResponse:
    return _owned(service.finish_upload(db, storage, user.id, file_id))


@router.get("", response_model=FileList, summary="Your files, newest first")
def list_files(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> FileList:
    files, total = service.list_files(db, user.id, limit, offset)
    return FileList(items=[_owned(file) for file in files], total=total)


@router.get("/shared", response_model=FileList, summary="Files that others share with you")
def list_shared_files(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> FileList:
    files, total = sharing.list_shared_files(db, user.id, limit, offset)
    return FileList(items=[FileResponse.of(file) for file in files], total=total)


@router.get(
    "/{file_id}", response_model=FileResponse, summary="A file of yours, or shared with you"
)
def get_file(file_id: UUID, user: CurrentUser, db: DbSession) -> FileResponse:
    return FileResponse.of(sharing.open_file(db, user.id, file_id))


@router.get(
    "/{file_id}/links",
    response_model=FileLinksResponse,
    summary="Links to play and download a file",
)
def get_links(
    file_id: UUID, user: CurrentUser, db: DbSession, storage: FileStorage
) -> service.FileLinks:
    return service.create_links(db, storage, user.id, file_id)


@router.patch("/{file_id}", response_model=FileResponse, summary="Rename a file")
def rename_file(
    file_id: UUID, body: RenameRequest, user: CurrentUser, db: DbSession
) -> FileResponse:
    return _owned(service.rename_file(db, user.id, file_id, body.title))


@router.delete(
    "/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a file for good, or cancel its upload",
)
def delete_file(file_id: UUID, user: CurrentUser, db: DbSession) -> None:
    service.delete_file(db, user.id, file_id)


@router.get("/{file_id}/shares", response_model=ShareList, summary="Whom your file is shared with")
def list_shares(file_id: UUID, user: CurrentUser, db: DbSession) -> ShareList:
    shares = sharing.list_shares(db, user.id, file_id)
    return ShareList(items=[ShareResponse.model_validate(share) for share in shares])


@router.post(
    "/{file_id}/shares",
    response_model=ShareResponse,
    summary="Share your file, or change how it is shared with someone. Safe to repeat",
    description="The answer does not tell whether the address has an account. "
    "Without one, nobody gets access, also not by signing up later.",
)
def share_file(
    file_id: UUID, body: ShareRequest, user: CurrentUser, db: DbSession, settings: AppSettings
) -> FileShare:
    return sharing.share(
        db,
        settings,
        user.id,
        file_id,
        email=body.email,
        role=body.role,
        expires_at=body.expires_at,
    )


@router.delete(
    "/{file_id}/shares/{share_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Stop sharing your file with someone. Safe to repeat",
)
def stop_sharing(file_id: UUID, share_id: UUID, user: CurrentUser, db: DbSession) -> None:
    sharing.stop_sharing(db, user.id, file_id, share_id)


@router.get(
    "/{file_id}/history",
    response_model=FileHistory,
    summary="Who got access to your file, and who changed its text, newest first",
)
def get_history(
    file_id: UUID,
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> FileHistory:
    entries, total = history.list_history(db, user.id, file_id, limit, offset)
    return FileHistory(items=[FileEventResponse.of(entry) for entry in entries], total=total)


def _owned(file: MediaFile) -> FileResponse:
    return FileResponse.of(OpenedFile(file, Access.OWNER))
