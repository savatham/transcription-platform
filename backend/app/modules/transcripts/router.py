from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.modules.accounts.dependencies import CurrentUser, DbSession
from app.modules.transcripts import service
from app.modules.transcripts.models import Transcription
from app.modules.transcripts.schemas import (
    SegmentResponse,
    TranscriptionResponse,
    TranscriptionStatusList,
    TranscriptionStatusResponse,
)

router = APIRouter(tags=["transcripts"])


@router.post(
    "/files/{file_id}/transcription",
    response_model=TranscriptionStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Transcribe a file, or try again after a failure. Safe to repeat",
)
def start_transcription(file_id: UUID, user: CurrentUser, db: DbSession) -> Transcription:
    return service.start(db, user.id, file_id)


@router.get(
    "/files/{file_id}/transcription",
    response_model=TranscriptionResponse,
    summary="The status of a transcription, and its text",
)
def get_transcription(file_id: UUID, user: CurrentUser, db: DbSession) -> TranscriptionResponse:
    transcription, segments = service.read(db, user.id, file_id)
    state = TranscriptionStatusResponse.model_validate(transcription)
    return TranscriptionResponse(
        **state.model_dump(),
        is_test=transcription.engine == "fake",
        segments=[SegmentResponse.model_validate(segment) for segment in segments],
    )


@router.get(
    "/transcriptions",
    response_model=TranscriptionStatusList,
    summary="The status of several files' transcriptions, without the text",
)
def list_transcriptions(
    user: CurrentUser,
    db: DbSession,
    file_id: Annotated[list[UUID], Query(min_length=1, max_length=100)],
) -> TranscriptionStatusList:
    found = service.list_for_files(db, user.id, file_id)
    return TranscriptionStatusList(
        items=[TranscriptionStatusResponse.model_validate(item) for item in found]
    )
