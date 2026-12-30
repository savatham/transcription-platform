from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.config import Settings, get_settings
from app.modules.accounts.dependencies import CurrentUser, DbSession
from app.modules.transcripts import service
from app.modules.transcripts.documents import CONTENT_TYPES, DocumentFormat
from app.modules.transcripts.editing import Change, Removal, Saved
from app.modules.transcripts.models import Transcription
from app.modules.transcripts.schemas import (
    SegmentResponse,
    SpeakersChange,
    SpeakersResponse,
    TextChange,
    TextChangeResponse,
    TranscriptionResponse,
    TranscriptionStatusList,
    TranscriptionStatusResponse,
)
from app.modules.transcripts.speakers import Speakers
from app.modules.transcripts.timing import SaidWord

router = APIRouter(tags=["transcripts"])

AppSettings = Annotated[Settings, Depends(get_settings)]


@router.post(
    "/files/{file_id}/transcription",
    response_model=TranscriptionStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Transcribe a file, or try again after a failure. Safe to repeat",
)
def start_transcription(
    file_id: UUID, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Transcription:
    return service.start(db, settings, user.id, file_id)


@router.get(
    "/files/{file_id}/transcription",
    response_model=TranscriptionResponse,
    summary="The status of a transcription, and its text",
)
def get_transcription(file_id: UUID, user: CurrentUser, db: DbSession) -> TranscriptionResponse:
    current = service.read(db, user.id, file_id)
    state = TranscriptionStatusResponse.model_validate(current.transcription)
    return TranscriptionResponse(
        **state.model_dump(),
        is_test=current.transcription.engine == "fake",
        is_edited=current.is_edited,
        speakers=SpeakersResponse.model_validate(current.speakers),
        text_version=current.transcription.text_version,
        segments=[SegmentResponse.model_validate(item) for item in current.paragraphs],
    )


@router.put(
    "/files/{file_id}/transcription/segments",
    response_model=TextChangeResponse,
    summary="Correct, add and remove paragraphs, all or none of them. Safe to repeat",
    description="Refused if one of them was changed since `version`. "
    "Words without a time share the time between the words around them.",
)
def change_text(file_id: UUID, change: TextChange, user: CurrentUser, db: DbSession) -> Saved:
    changes = [
        Change(
            id=item.id,
            version=item.version,
            after=item.after,
            speaker=item.speaker,
            words=[SaidWord(text=w.text, start=w.start, end=w.end) for w in item.words],
        )
        for item in change.changed
    ]
    removals = [Removal(item.id, item.version) for item in change.removed]
    return service.change_text(db, user.id, file_id, changes, removals)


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
