"""What was done with a file: who got access, and who changed its text."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.accounts.service import find_emails
from app.modules.media import repository
from app.modules.media.access import Access
from app.modules.media.models import FileEvent, FileEventAction
from app.modules.media.service import find_file

TextAction = Literal[
    FileEventAction.TEXT_CHANGED, FileEventAction.SPEAKERS_NAMED, FileEventAction.RESTORED
]

# The browser saves every few seconds while somebody types.
_ONE_ENTRY_PER = timedelta(hours=1)


@dataclass(frozen=True)
class HistoryEntry:
    event: FileEvent
    # Null once that user is gone.
    by: str | None


def record_text_change(db: Session, user_id: UUID, file_id: UUID, action: TextAction) -> None:
    """The caller has checked the access, keeps others from changing the text, and commits."""
    # After a restore, or a change of who has access, the history must tell who went on.
    hour_ago = datetime.now(UTC) - _ONE_ENTRY_PER
    since = max(hour_ago, repository.find_last_turn(db, file_id) or hour_ago)
    is_repeated = action is not FileEventAction.RESTORED and repository.has_event(
        db, file_id, user_id, action, since
    )
    if not is_repeated:
        repository.add_event(db, FileEvent(media_file_id=file_id, actor_id=user_id, action=action))


def list_history(
    db: Session, owner_id: UUID, file_id: UUID, limit: int, offset: int
) -> tuple[list[HistoryEntry], int]:
    """Newest first. Only for the owner, because it names everybody with access."""
    find_file(db, owner_id, file_id, Access.OWNER)
    events, total = repository.list_events(db, file_id, limit, offset)
    emails = find_emails(db, {event.actor_id for event in events if event.actor_id})
    entries = [
        HistoryEntry(event, emails.get(event.actor_id) if event.actor_id else None)
        for event in events
    ]
    return entries, total
