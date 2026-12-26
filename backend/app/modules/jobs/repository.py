"""All database access for jobs. The caller commits."""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import Connection, func, select
from sqlalchemy.orm import Session

from app.modules.jobs.models import Job


def add_job(db: Session, kind: str, subject_id: UUID, run_after: datetime) -> None:
    db.add(Job(kind=kind, subject_id=subject_id, run_after=run_after))


def list_due(db: Session, kinds: Collection[str], now: datetime, limit: int) -> list[UUID]:
    due = select(Job.id).where(Job.run_after <= now, Job.kind.in_(kinds))
    return list(db.scalars(due.order_by(Job.run_after).limit(limit)))


def find_due(db: Session, id: UUID, now: datetime) -> Job | None:
    return db.scalar(select(Job).where(Job.id == id, Job.run_after <= now))


def find_job(db: Session, id: UUID) -> Job | None:
    return db.get(Job, id)


def exists(db: Session, kind: str, subject_id: UUID) -> bool:
    query = select(Job.id).where(Job.kind == kind, Job.subject_id == subject_id)
    return db.scalar(query) is not None


def try_claim(connection: Connection, id: UUID) -> bool:
    """Claim a job until `release`, or until this connection ends, however that happens."""
    key = func.hashtextextended(str(id), 0)
    return bool(connection.scalar(select(func.pg_try_advisory_lock(key))))


def release(connection: Connection, id: UUID) -> None:
    connection.execute(select(func.pg_advisory_unlock(func.hashtextextended(str(id), 0))))
