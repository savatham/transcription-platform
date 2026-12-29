from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.modules.accounts.dependencies import CurrentUser, DbSession
from app.modules.transcripts import service
from app.modules.transcripts.documents import CONTENT_TYPES, DocumentFormat
from app.modules.transcripts.models import Transcription, TranscriptSegment
from app.modules.transcripts.schemas import (
    SegmentChange,
    SegmentResponse,
    SpeakersChange,
    SpeakersResponse,
    TranscriptionResponse,
    TranscriptionStatusList,
    TranscriptionStatusResponse,
)
from app.modules.transcripts.speakers import Speakers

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
    speakers = service.speakers_of(transcription, [segment.speaker for segment in segments])
    return TranscriptionResponse(
        **state.model_dump(),
        is_test=transcription.engine == "fake",
        speakers=SpeakersResponse.model_validate(speakers),
        segments=[SegmentResponse.model_validate(segment) for segment in segments],
    )


@router.put(
    "/files/{file_id}/transcription/segments/{segment_id}",
    response_model=SegmentResponse,
    summary="Correct the text of one paragraph. Safe to repeat",
    description="Unchanged words keep their times. New words share the time between them.",
)
def change_segment(
    file_id: UUID, segment_id: UUID, change: SegmentChange, user: CurrentUser, db: DbSession
) -> TranscriptSegment:
    return service.change_text(db, user.id, file_id, segment_id, change.text, change.version)


@router.put(
    "/files/{file_id}/transcription/speakers",
    response_model=SpeakersResponse,
    summary="Name the speakers. Safe to repeat",
    description="Speakers that are left out keep their names.",
)
def change_speakers(
    file_id: UUID, change: SpeakersChange, user: CurrentUser, db: DbSession
) -> Speakers:
    return service.rename_speakers(db, user.id, file_id, change.names, change.version)


@router.delete(
    "/files/{file_id}/transcription/edits",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Bring back the original text and speakers. Safe to repeat",
)
def restore_original(file_id: UUID, user: CurrentUser, db: DbSession) -> None:
    service.restore_original(db, user.id, file_id)


@router.get(
    "/files/{file_id}/transcription/document",
    response_class=Response,
    responses={
        200: {
            "description": "The file, with its name in Content-Disposition",
            "content": {
                kind.split(";")[0]: {"schema": {"type": "string", "format": "binary"}}
                for kind in CONTENT_TYPES.values()
            },
        }
    },
    summary="A transcript as a text, Word or PDF file",
)
def download_transcript(
    file_id: UUID,
    user: CurrentUser,
    db: DbSession,
    format: DocumentFormat,
    speakers: Annotated[bool, Query(description="Say who is speaking")] = True,
    times: Annotated[bool, Query(description="Say when each paragraph starts")] = True,
) -> Response:
    name, content = service.create_document(
        db, user.id, file_id, format, speakers=speakers, times=times
    )
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"}
    return Response(content, media_type=CONTENT_TYPES[format], headers=headers)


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
