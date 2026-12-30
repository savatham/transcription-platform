"""All database access for minutes. The caller commits."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.modules.media.models import FileStatus, MediaFile
from app.modules.minutes.models import MinutesEntry, Reason


def wait_for_turn(db: Session, user_id: UUID) -> None:
    """Until the caller commits, others changing this user's minutes wait here."""
    _lock(db, f"minutes {user_id}")


def wait_for_site_turn(db: Session) -> None:
    """The same for what the whole site uses. Always after `wait_for_turn`, never before it."""
    _lock(db, "minutes of the whole site")


def _lock(db: Session, name: str) -> None:
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(name, 0))))


def has_free_minutes(db: Session, user_id: UUID) -> bool:
    query = select(MinutesEntry.id).where(
        MinutesEntry.user_id == user_id, MinutesEntry.reason == Reason.FREE
    )
    return db.scalar(query) is not None


def add_free_minutes(db: Session, user_id: UUID, minutes: int, now: datetime) -> None:
    """Does nothing if the user has had them."""
    db.execute(
        insert(MinutesEntry)
        .values(
            id=uuid4(),
            user_id=user_id,
            minutes=minutes,
            reason=Reason.FREE,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(index_elements=["user_id"], index_where=text("reason = 'free'"))
    )


def add(db: Session, entry: MinutesEntry) -> None:
    db.add(entry)
    db.flush()


def find(db: Session, id: UUID) -> MinutesEntry | None:
    return db.get(MinutesEntry, id)


_sum = func.coalesce(func.sum(MinutesEntry.minutes), 0)


def balance(db: Session, user_id: UUID) -> int:
    return db.scalars(select(_sum).where(MinutesEntry.user_id == user_id)).one()


def added_by_test_payments(db: Session, user_id: UUID, since: datetime) -> int:
    query = select(_sum).where(
        MinutesEntry.user_id == user_id,
        MinutesEntry.reason == Reason.TEST_PAYMENT,
        MinutesEntry.created_at >= since,
    )
    return db.scalars(query).one()


def used_by_everyone(db: Session, since: datetime) -> int:
    """Also what was returned: a failed attempt may have cost us money all the same."""
    query = select(_sum).where(
        MinutesEntry.reason == Reason.TRANSCRIPTION, MinutesEntry.created_at >= since
    )
    return -db.scalars(query).one()


def find_charge(db: Session, transcription_id: UUID) -> MinutesEntry | None:
    query = select(MinutesEntry).where(
        MinutesEntry.transcription_id == transcription_id,
        MinutesEntry.reason == Reason.TRANSCRIPTION,
    )
    return db.scalar(query.order_by(MinutesEntry.created_at.desc()).limit(1))


def still_charged(db: Session, transcription_id: UUID) -> int:
    """What was taken for a transcription and not returned."""
    query = select(_sum).where(MinutesEntry.transcription_id == transcription_id)
    return -db.scalars(query).one()


@dataclass(frozen=True)
class HistoryItem:
    id: UUID
    created_at: datetime
    minutes: int
    reason: str
    # Null if it was not about a file, or the file was deleted.
    file_id: UUID | None
    file_title: str | None


def list_entries(
    db: Session, user_id: UUID, limit: int, offset: int
) -> tuple[list[HistoryItem], int]:
    """Return one page, newest first, and the number of entries in total."""
    page = (
        select(
            MinutesEntry.id,
            MinutesEntry.created_at,
            MinutesEntry.minutes,
            MinutesEntry.reason,
            MediaFile.id,
            MediaFile.title,
        )
        .outerjoin(
            MediaFile,
            (MediaFile.id == MinutesEntry.media_file_id) & (MediaFile.status != FileStatus.DELETED),
        )
        .where(MinutesEntry.user_id == user_id)
        .order_by(MinutesEntry.created_at.desc(), MinutesEntry.id)
        .limit(limit)
        .offset(offset)
    )
    total = select(func.count()).select_from(MinutesEntry).where(MinutesEntry.user_id == user_id)
    return [HistoryItem(*row) for row in db.execute(page)], db.scalars(total).one()
