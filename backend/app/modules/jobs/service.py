"""A job queue inside PostgreSQL.

A worker holds a claim on its database connection while it works. If the worker dies, PostgreSQL
ends the claim at once (within a minute if its whole machine is gone) and another worker can take
over. A job can therefore run more than once,
so handlers must be safe to repeat.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.logging import request_id_var
from app.modules.jobs import repository
from app.modules.jobs.models import Job

MAXIMUM_ATTEMPTS = 5
# More than the number of workers, so that a free one always sees a job nobody has claimed.
_CANDIDATES = 50

logger = logging.getLogger(__name__)


class StopWorker(BaseException):
    """Raised inside a running job when the worker is told to stop."""


@dataclass(frozen=True)
class Handler:
    run: Callable[[UUID], None]
    # Called after the last failed attempt, to tell the user. Without it, the job is tried until it
    # works.
    give_up: Callable[[UUID], None] | None


def enqueue(db: Session, kind: str, subject_id: UUID, run_after: datetime | None = None) -> None:
    """The job exists only if the caller commits, together with whatever it is about."""
    repository.add_job(db, kind, subject_id, run_after or datetime.now(UTC))


def is_unfinished(db: Session, kind: str, subject_id: UUID) -> bool:
    return repository.exists(db, kind, subject_id)


def run_next(engine: Engine, handlers: Mapping[str, Handler]) -> bool:
    """Run one job that is due. Return False if there is none."""
    with Session(engine) as db:
        # Kinds this worker does not know wait for a newer one, for example during an update.
        candidates = repository.list_due(db, handlers.keys(), datetime.now(UTC), _CANDIDATES)
    # Autocommit: a transaction left open for the whole job would slow the database down.
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as claims:
        for id in candidates:
            if not repository.try_claim(claims, id):
                continue
            try:
                if _run(engine, handlers, id):
                    return True
            finally:
                repository.release(claims, id)
    return False


def _run(engine: Engine, handlers: Mapping[str, Handler], id: UUID) -> bool:
    with Session(engine, expire_on_commit=False) as db:
        job = repository.find_due(db, id, datetime.now(UTC))
        if job is None:  # finished by another worker before we claimed it
            return False
        # Counted before running, so a job that crashes the whole worker is not repeated forever.
        job.attempts += 1
        db.commit()

    request_id = request_id_var.set(f"job-{id}")
    try:
        _attempt(engine, handlers[job.kind], job)
    finally:
        request_id_var.reset(request_id)
    return True


def _attempt(engine: Engine, handler: Handler, job: Job) -> None:
    context = {"context": {"kind": job.kind, "attempt": job.attempts}}
    try:
        # Beyond the maximum only if the worker itself crashed every time.
        if job.attempts <= MAXIMUM_ATTEMPTS or handler.give_up is None:
            handler.run(job.subject_id)
            logger.info("Job finished", extra=context)
            _delete(engine, job.id)
            return
    except StopWorker:
        # Not the job's fault, so it does not count.
        _change(engine, job.id, attempts=job.attempts - 1, run_after=datetime.now(UTC))
        raise
    except Exception:
        logger.exception("Job failed", extra=context)
        if job.attempts < MAXIMUM_ATTEMPTS or handler.give_up is None:
            wait = timedelta(seconds=10 * 4 ** min(job.attempts - 1, 4))  # 10 s up to 43 min
            _change(engine, job.id, attempts=job.attempts, run_after=datetime.now(UTC) + wait)
            return
    if handler.give_up is not None:
        handler.give_up(job.subject_id)
    logger.error("Job given up", extra=context)
    _delete(engine, job.id)


def _delete(engine: Engine, id: UUID) -> None:
    with Session(engine) as db:
        if job := repository.find_job(db, id):
            db.delete(job)
        db.commit()


def _change(engine: Engine, id: UUID, *, attempts: int, run_after: datetime) -> None:
    with Session(engine) as db:
        if job := repository.find_job(db, id):
            job.attempts, job.run_after = attempts, run_after
        db.commit()
