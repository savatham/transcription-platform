"""Getting and using minutes, with the real database and queue."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.asr.base import CannotTranscribe
from app.integrations.storage import S3Storage
from app.modules.jobs.models import Job
from app.modules.jobs.service import run_next
from app.modules.media.models import FileStatus, MediaFile
from app.modules.media.removal import REMOVE_FINALLY
from app.modules.minutes.models import MinutesEntry
from app.modules.transcripts import transcribing
from app.modules.transcripts.models import Transcription, TranscriptionStatus
from app.workers.main import create_handlers
from tests.integration.conftest import SignedIn
from tests.integration.test_transcripts import ScriptedEngine, fail_with, url, work
from tests.integration.uploads import start

AddRecording = Callable[..., str]


@pytest.fixture
def add_recording(database: Engine) -> AddRecording:
    """Add a file that has passed its checks. Nothing is stored for it."""

    def add(browser: TestClient, minutes: float = 1) -> str:
        id = str(start(browser).json()["id"])
        with Session(database) as db:
            file = db.get_one(MediaFile, UUID(id))
            file.status, file.uploaded_at = FileStatus.READY, datetime.now(UTC)
            file.number = db.scalars(select(func.count()).select_from(MediaFile)).one()
            file.prepared_key, file.duration_seconds = f"prepared/{id}", minutes * 60
            db.commit()
        return id

    return add


def balance(browser: TestClient) -> int:
    return int(browser.get("/api/v1/minutes").json()["balance"])


def history(browser: TestClient) -> list[tuple[str, int]]:
    items = browser.get("/api/v1/minutes/history").json()["items"]
    return [(item["reason"], item["minutes"]) for item in items]


def pay(browser: TestClient, minutes: int, id: str | None = None, card: str = "accepted") -> Any:
    body = {"id": id or str(uuid4()), "minutes": minutes, "card": card}
    return browser.post("/api/v1/minutes/test-payments", json=body)


def code(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["error"]["code"]


def move_to_yesterday(database: Engine) -> None:
    with Session(database) as db:
        yesterday = MinutesEntry.created_at - timedelta(days=1)
        db.execute(update(MinutesEntry).values(created_at=yesterday))
        db.commit()


def test_free_minutes_are_given_once(signed_in: SignedIn) -> None:
    browser = signed_in()

    with ThreadPoolExecutor() as pool:
        assert list(pool.map(lambda _: balance(browser), range(8))) == [10] * 8

    assert history(browser) == [("free", 10)]


def test_a_transcription_uses_minutes(signed_in: SignedIn, add_recording: AddRecording) -> None:
    browser, other = signed_in(), signed_in()
    id = add_recording(browser, minutes=3.5)
    assert browser.get(f"/api/v1/files/{id}").json()["transcription_minutes"] == 4

    assert browser.post(url(id)).status_code == 202

    assert balance(browser) == 6
    newest = browser.get("/api/v1/minutes/history", params={"limit": 1}).json()
    assert newest["total"] == 2
    item = newest["items"][0]
    assert (item["reason"], item["minutes"]) == ("transcription", -4)
    assert (item["file_id"], item["file_title"]) == (id, "talk.mp3")
    assert (balance(other), history(other)) == (10, [("free", 10)])


def test_too_few_minutes_start_nothing(
    signed_in: SignedIn, add_recording: AddRecording, database: Engine
) -> None:
    browser = signed_in()
    id = add_recording(browser, minutes=11)

    answer = browser.post(url(id))

    assert code(answer) == (402, "not_enough_minutes")
    assert answer.json()["error"]["message"] == "This recording needs 11 minutes, and you have 10."
    assert browser.get(url(id)).status_code == 404
    with Session(database) as db:
        assert db.scalars(select(func.count()).select_from(Job)).one() == 0
    assert balance(browser) == 10

    assert pay(browser, 30).json()["balance"] == 40
    assert browser.post(url(id)).status_code == 202
    assert balance(browser) == 29


def test_starting_one_file_many_times_charges_once(
    signed_in: SignedIn, add_recording: AddRecording
) -> None:
    browser = signed_in()
    id = add_recording(browser, minutes=4)

    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(lambda _: browser.post(url(id)).status_code, range(8)))

    assert answers == [202] * 8
    assert balance(browser) == 6


def test_many_files_at_once_never_use_more_than_there_is(
    signed_in: SignedIn, add_recording: AddRecording
) -> None:
    browser = signed_in()
    ids = [add_recording(browser, minutes=4) for _ in range(6)]

    with ThreadPoolExecutor() as pool:
        answers = sorted(pool.map(lambda id: browser.post(url(id)).status_code, ids))

    assert answers == [202, 202, 402, 402, 402, 402]
    assert balance(browser) == 2


def test_a_failure_returns_the_minutes_and_trying_again_takes_them_again(
    signed_in: SignedIn, add_recording: AddRecording, database: Engine
) -> None:
    browser = signed_in()
    id = add_recording(browser, minutes=4)
    browser.post(url(id))
    with Session(database) as db:
        transcription_id = db.scalars(select(Transcription.id)).one()

    transcribing.give_up(database, transcription_id)
    transcribing.give_up(database, transcription_id)

    assert balance(browser) == 10
    with Session(database) as db:
        db.query(Job).delete()  # what the worker does last
        db.commit()
    assert browser.post(url(id)).status_code == 202
    assert balance(browser) == 6
    transcribing.give_up(database, transcription_id)
    assert balance(browser) == 10
    assert sorted(history(browser)) == [
        ("free", 10),
        ("returned", 4),
        ("returned", 4),
        ("transcription", -4),
        ("transcription", -4),
    ]


@pytest.mark.parametrize("is_success", [True, False])
def test_only_a_result_costs_minutes(
    signed_in: SignedIn,
    add_recording: AddRecording,
    database: Engine,
    storage: S3Storage,
    tmp_path: Any,
    is_success: bool,
) -> None:
    browser = signed_in()
    id = add_recording(browser, minutes=12.5 / 60)
    (tmp_path / "sound").write_bytes(b"sound")
    storage.upload(tmp_path / "sound", f"prepared/{id}", "audio/mp4")
    browser.post(url(id))
    assert balance(browser) == 9

    failure = fail_with(CannotTranscribe("Too noisy."))
    assert work(database, storage, ScriptedEngine() if is_success else ScriptedEngine(failure))

    assert balance(browser) == (9 if is_success else 10)


@pytest.mark.parametrize(("status", "left"), [("queued", 10), ("processing", 6)])
def test_deleting_a_file_returns_minutes_only_before_it_was_sent(
    signed_in: SignedIn,
    add_recording: AddRecording,
    database: Engine,
    storage: S3Storage,
    status: str,
    left: int,
) -> None:
    browser = signed_in()
    id = add_recording(browser, minutes=4)
    browser.post(url(id))
    with Session(database) as db:
        db.execute(update(Transcription).values(status=TranscriptionStatus(status)))
        db.commit()

    assert browser.delete(f"/api/v1/files/{id}").status_code == 204
    while run_next(database, create_handlers(database, storage, ScriptedEngine(), Settings())):
        pass

    assert balance(browser) == left
    items = browser.get("/api/v1/minutes/history").json()["items"]
    assert {(item["file_id"], item["file_title"]) for item in items} == {(None, None)}


def test_the_whole_site_has_a_daily_limit(
    signed_in: SignedIn, add_recording: AddRecording, database: Engine
) -> None:
    first, second = (signed_in(daily_transcription_minutes=12) for _ in range(2))
    assert first.post(url(add_recording(first, minutes=8))).status_code == 202
    id = add_recording(second, minutes=5)

    assert code(second.post(url(id))) == (429, "site_limit_reached")
    assert balance(second) == 10
    assert second.post(url(add_recording(second, minutes=4))).status_code == 202

    move_to_yesterday(database)
    assert second.post(url(id)).status_code == 202


def test_a_payment_sent_twice_counts_once(signed_in: SignedIn) -> None:
    browser, other, id = signed_in(), signed_in(), str(uuid4())

    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(lambda _: pay(browser, 30, id), range(6)))

    assert [answer.json()["balance"] for answer in answers] == [40] * 6
    assert code(pay(browser, 60, id)) == (409, "payment_mismatch")
    assert code(pay(other, 30, id)) == (409, "payment_mismatch")
    assert (balance(browser), balance(other)) == (40, 10)


def test_a_declined_card_adds_nothing(signed_in: SignedIn) -> None:
    browser, id = signed_in(), str(uuid4())

    assert code(pay(browser, 30, id, card="declined")) == (402, "card_declined")
    assert history(browser) == [("free", 10)]

    assert pay(browser, 30, id).json()["balance"] == 40
    # The answer may have been lost: what was paid stays paid.
    assert pay(browser, 30, id, card="declined").json()["balance"] == 40


def test_test_payments_have_a_daily_limit(signed_in: SignedIn, database: Engine) -> None:
    browser = signed_in()
    assert pay(browser, 60).json()["test_payment"] == {
        "packages": [
            {"minutes": 30, "price": 149},
            {"minutes": 60, "price": 249},
            {"minutes": 120, "price": 449},
        ],
        "left_today": 60,
    }

    assert code(pay(browser, 120)) == (429, "test_limit_reached")
    assert pay(browser, 60).json()["balance"] == 130
    assert code(pay(browser, 30)) == (429, "test_limit_reached")

    move_to_yesterday(database)
    assert pay(browser, 30).json()["balance"] == 160


def test_other_amounts_are_refused(signed_in: SignedIn) -> None:
    browser = signed_in()
    for minutes in (0, -30, 45, 100_000):
        assert code(pay(browser, minutes)) == (422, "invalid_request")
    assert balance(browser) == 10


def test_test_payments_can_be_switched_off(signed_in: SignedIn) -> None:
    browser = signed_in(test_payments=False)

    assert code(pay(browser, 30)) == (403, "test_payments_off")

    assert browser.get("/api/v1/minutes").json() == {"balance": 10, "test_payment": None}


def test_minutes_need_a_signed_in_user(new_browser: Callable[..., TestClient]) -> None:
    visitor = new_browser()
    assert visitor.get("/api/v1/minutes").status_code == 401
    assert visitor.get("/api/v1/minutes/history").status_code == 401
    assert pay(visitor, 30).status_code == 401


def test_users_starting_at_once_stay_below_the_limit_of_the_site(
    signed_in: SignedIn, add_recording: AddRecording
) -> None:
    browsers = [signed_in(daily_transcription_minutes=12) for _ in range(6)]
    ids = [add_recording(browser, minutes=5) for browser in browsers]

    with ThreadPoolExecutor() as pool:
        answers = pool.map(lambda pair: pair[0].post(url(pair[1])), zip(browsers, ids, strict=True))
        assert sorted(answer.status_code for answer in answers) == [202, 202, 429, 429, 429, 429]


@pytest.mark.parametrize("is_from_yesterday", [True, False])
def test_returned_minutes_do_not_raise_the_limit_of_the_site(
    signed_in: SignedIn, add_recording: AddRecording, database: Engine, is_from_yesterday: bool
) -> None:
    first, second = (signed_in(daily_transcription_minutes=12) for _ in range(2))
    first.post(url(add_recording(first, minutes=8)))
    if is_from_yesterday:
        move_to_yesterday(database)
        assert second.post(url(add_recording(second, minutes=8))).status_code == 202
    with Session(database) as db:
        oldest = select(Transcription.id).order_by(Transcription.created_at).limit(1)
        transcription_id = db.scalars(oldest).one()

    with ThreadPoolExecutor() as pool:
        list(pool.map(lambda _: transcribing.give_up(database, transcription_id), range(6)))

    assert balance(first) == 10
    assert code(first.post(url(add_recording(first, minutes=5)))) == (429, "site_limit_reached")


def test_nothing_is_returned_for_a_transcription_from_before_minutes(
    signed_in: SignedIn, add_recording: AddRecording, database: Engine
) -> None:
    browser = signed_in()
    browser.post(url(add_recording(browser, minutes=4)))
    with Session(database) as db:
        db.query(MinutesEntry).delete()
        db.commit()
        transcription_id = db.scalars(select(Transcription.id)).one()

    transcribing.give_up(database, transcription_id)

    assert history(browser) == [("free", 10)]


def test_minutes_come_back_even_if_only_the_final_removal_runs(
    signed_in: SignedIn, add_recording: AddRecording, database: Engine, storage: S3Storage
) -> None:
    browser = signed_in()
    id = add_recording(browser, minutes=4)
    browser.post(url(id))
    browser.delete(f"/api/v1/files/{id}")

    handlers = create_handlers(database, storage, ScriptedEngine(), Settings())
    handlers[REMOVE_FINALLY].run(UUID(id))

    with Session(database) as db:
        assert db.get(MediaFile, UUID(id)) is None
    assert balance(browser) == 10
    assert len(history(browser)) == 3


def test_payments_at_once_stay_below_the_daily_limit(signed_in: SignedIn) -> None:
    browser = signed_in()

    with ThreadPoolExecutor() as pool:
        answers = sorted(pool.map(lambda _: pay(browser, 60).status_code, range(6)))

    assert answers == [200, 200, 429, 429, 429, 429]
    assert balance(browser) == 130
