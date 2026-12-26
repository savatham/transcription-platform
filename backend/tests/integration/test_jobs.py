from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from app.modules.jobs import repository
from app.modules.jobs.models import Job
from app.modules.jobs.service import MAXIMUM_ATTEMPTS, Handler, StopWorker, enqueue, run_next


def nothing(subject: UUID) -> None:
    pass


def add(database: Engine) -> UUID:
    subject = uuid4()
    with Session(database) as db:
        enqueue(db, "test", subject)
        db.commit()
    return subject


def only_job(database: Engine) -> Job:
    with Session(database) as db:
        return db.scalars(select(Job)).one()


def make_due(database: Engine) -> None:
    with Session(database) as db:
        db.execute(update(Job).values(run_after=datetime.now(UTC)))
        db.commit()


def handler(
    run: Callable[[UUID], None], give_up: Callable[[UUID], None] = nothing
) -> dict[str, Handler]:
    return {"test": Handler(run, give_up)}


def test_workers_share_the_jobs_and_run_each_once(database: Engine) -> None:
    subjects = [add(database) for _ in range(6)]
    done: list[UUID] = []

    def work(_: int) -> None:
        while run_next(database, handler(done.append)):
            pass

    with ThreadPoolExecutor() as pool:
        list(pool.map(work, range(4)))

    assert sorted(done) == sorted(subjects)


def test_a_claimed_job_is_left_alone_until_its_worker_is_gone(database: Engine) -> None:
    subject = add(database)
    done: list[UUID] = []
    with database.connect() as other_worker:
        assert repository.try_claim(other_worker, only_job(database).id)
        assert not run_next(database, handler(done.append))
    # Closed without giving the claim back, as after a crash.

    assert run_next(database, handler(done.append))
    assert done == [subject]


def test_a_failing_job_is_tried_again_later_and_then_given_up(database: Engine) -> None:
    subject = add(database)
    runs: list[UUID] = []
    given_up: list[UUID] = []

    def fail(subject: UUID) -> None:
        runs.append(subject)
        raise RuntimeError

    for attempt in range(1, MAXIMUM_ATTEMPTS + 1):
        assert run_next(database, handler(fail, given_up.append))
        assert not run_next(database, handler(fail, given_up.append))
        assert len(runs) == attempt
        if attempt < MAXIMUM_ATTEMPTS:
            assert given_up == []
            assert only_job(database).run_after > datetime.now(UTC) + timedelta(seconds=5)
            make_due(database)

    assert given_up == [subject]
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 0


def test_a_job_that_always_crashes_the_worker_is_given_up(database: Engine) -> None:
    subject = add(database)
    with Session(database) as db:
        db.execute(update(Job).values(attempts=MAXIMUM_ATTEMPTS))
        db.commit()
    runs: list[UUID] = []
    given_up: list[UUID] = []

    assert run_next(database, handler(runs.append, given_up.append))

    assert (runs, given_up) == ([], [subject])


def test_stopping_the_worker_puts_the_job_back(database: Engine) -> None:
    subject = add(database)

    def stop(_: UUID) -> None:
        raise StopWorker

    with pytest.raises(StopWorker):
        run_next(database, handler(stop))

    assert only_job(database).attempts == 0
    done: list[UUID] = []
    assert run_next(database, handler(done.append))
    assert done == [subject]


def test_a_job_that_must_succeed_is_never_given_up(database: Engine) -> None:
    subject = add(database)
    with Session(database) as db:
        db.execute(update(Job).values(attempts=MAXIMUM_ATTEMPTS * 10))
        db.commit()

    def fail(_: UUID) -> None:
        raise RuntimeError

    assert run_next(database, {"test": Handler(fail, None)})
    assert only_job(database).run_after < datetime.now(UTC) + timedelta(hours=1)

    make_due(database)
    done: list[UUID] = []
    assert run_next(database, {"test": Handler(done.append, None)})
    assert done == [subject]


def test_a_job_for_a_newer_worker_waits_and_blocks_nothing(database: Engine) -> None:
    with Session(database) as db:
        enqueue(db, "from_the_future", uuid4())
        db.commit()
    subject = add(database)
    done: list[UUID] = []

    assert run_next(database, handler(done.append))
    assert not run_next(database, handler(done.append))

    assert done == [subject]
    assert only_job(database).attempts == 0
