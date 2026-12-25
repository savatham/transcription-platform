"""Uses the real database and the real storage service."""

import urllib.request
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime
from urllib.error import HTTPError
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, event, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.storage import S3Storage, get_storage
from app.modules.accounts.models import User
from app.modules.accounts.service import start_session
from app.modules.media.formats import CONTENT_TYPES
from app.modules.media.models import MediaFile
from tests.integration.conftest import NewBrowser

MP3 = b"ID3" + b"\x00" * 97

SignedIn = Callable[..., TestClient]


@pytest.fixture
def storage() -> Iterator[S3Storage]:
    storage = S3Storage(Settings().model_copy(update={"s3_bucket": "test"}))
    with suppress(storage._client.exceptions.BucketAlreadyOwnedByYou):
        storage._client.create_bucket(Bucket="test")
    yield storage
    for file in storage._client.list_objects_v2(Bucket="test").get("Contents", []):
        storage.delete(file["Key"])


@pytest.fixture
def signed_in(new_browser: NewBrowser, database: Engine, storage: S3Storage) -> SignedIn:
    """Each call returns a browser signed in as a new user."""

    def open_browser(**settings: object) -> TestClient:
        # Not from the environment, which a developer may have changed.
        limits = {"max_upload_bytes": 2 * 1024**3, "allowed_file_types": list(CONTENT_TYPES)}
        browser = new_browser(**{**limits, **settings})
        browser.app.dependency_overrides[get_storage] = lambda: storage  # type: ignore[attr-defined]
        with Session(database) as db:
            user = User(email=f"{uuid4()}@example.com", password_hash="unused")  # noqa: S106
            db.add(user)
            db.flush()
            browser.cookies.set("session", start_session(db, Settings(), user))
            db.commit()
        return browser

    return open_browser


def start(browser: TestClient, filename: str = "talk.mp3", size: int = len(MP3)) -> Response:
    body = {"filename": filename, "size_bytes": size}
    return browser.post("/api/v1/files", json=body)


def send(started: Response, content: bytes, without: str = "") -> int:
    """Upload the way a browser does and return the storage's status code."""
    answer = started.json()
    headers = {k: v for k, v in answer["upload_headers"].items() if k != without}
    request = urllib.request.Request(  # noqa: S310
        answer["upload_url"], data=content, headers=headers, method="PUT"
    )
    try:
        with urllib.request.urlopen(request) as reply:  # noqa: S310
            return int(reply.status)
    except HTTPError as error:
        return error.code


def finish(browser: TestClient, started: Response) -> Response:
    return browser.post(f"/api/v1/files/{started.json()['id']}/finish")


def upload(browser: TestClient, filename: str = "talk.mp3") -> Response:
    started = start(browser, filename)
    assert send(started, MP3) == 200
    return finish(browser, started)


def code(response: Response) -> object:
    return response.json()["error"]["code"]


def names(browser: TestClient, query: str = "") -> list[str]:
    return [f["original_filename"] for f in browser.get(f"/api/v1/files{query}").json()["items"]]


def test_an_uploaded_file_appears_in_the_list(signed_in: SignedIn) -> None:
    browser = signed_in()
    started = start(browser, "C:\\fakepath\\My\u202ftalk \u202e\n👩\u200d🏫.MP3")
    assert started.status_code == 201
    assert names(browser) == []

    assert send(started, MP3) == 200
    finished = finish(browser, started)

    assert finished.status_code == 200
    listed = browser.get("/api/v1/files").json()
    assert listed == {"items": [finished.json()], "total": 1}
    assert finished.json()["original_filename"] == "My talk 👩\u200d🏫.MP3"
    assert finished.json()["size_bytes"] == len(MP3)
    age = datetime.now(UTC) - datetime.fromisoformat(finished.json()["uploaded_at"])
    assert abs(age.total_seconds()) < 60
    assert finish(browser, started).json() == finished.json()


def test_the_newest_files_come_first_in_pages(signed_in: SignedIn) -> None:
    browser = signed_in()
    for name in ("1.mp3", "2.mp3", "3.mp3"):
        assert upload(browser, name).is_success

    assert names(browser, "?limit=2") == ["3.mp3", "2.mp3"]
    assert names(browser, "?limit=2&offset=2") == ["1.mp3"]
    assert browser.get("/api/v1/files?limit=2").json()["total"] == 3


def test_nobody_can_reach_the_files_of_others(signed_in: SignedIn, new_browser: NewBrowser) -> None:
    owner, other, stranger = signed_in(), signed_in(), new_browser()
    started = start(owner)
    send(started, MP3)

    theirs = finish(other, started)
    missing = other.post(f"/api/v1/files/{uuid4()}/finish")

    assert (theirs.status_code, code(theirs)) == (404, "file_not_found")
    assert theirs.json()["error"]["message"] == missing.json()["error"]["message"]
    assert finish(owner, started).is_success
    assert finish(other, started).status_code == 404
    assert names(other) == []
    assert finish(stranger, started).status_code == 401
    assert start(stranger).status_code == 401
    assert stranger.get("/api/v1/files").status_code == 401


def test_limits_come_from_the_settings(signed_in: SignedIn) -> None:
    default = signed_in()
    limit = 2 * 1024**3
    assert Settings.model_fields["max_upload_bytes"].default == limit
    assert default.get("/api/v1/files/upload-rules").json()["max_bytes"] == limit
    assert start(default, size=limit).status_code == 201
    too_large = start(default, size=limit + 1)
    assert (too_large.status_code, code(too_large)) == (413, "file_too_large")
    assert "The limit is 2 GB." in too_large.json()["error"]["message"]

    changed = signed_in(max_upload_bytes=1024**2, allowed_file_types=["wav"])
    assert changed.get("/api/v1/files/upload-rules").json() == {
        "max_bytes": 1024**2,
        "file_types": ["wav"],
    }
    assert start(changed, "a.wav", 1024**2).status_code == 201
    assert "The limit is 1 MB." in start(changed, "a.wav", 1024**2 + 1).json()["error"]["message"]
    refused = start(changed)
    assert (refused.status_code, code(refused)) == (415, "unsupported_file_type")


@pytest.mark.parametrize("filename", ["notes.txt", "mp3", "talk.mp3.exe", "talk."])
def test_other_types_are_refused(signed_in: SignedIn, filename: str) -> None:
    assert code(start(signed_in(), filename)) == "unsupported_file_type"


def test_a_renamed_text_file_is_refused_and_removed(
    signed_in: SignedIn, storage: S3Storage, database: Engine
) -> None:
    browser = signed_in()
    started = start(browser)
    with Session(database) as db:
        key = db.scalars(select(MediaFile.storage_key)).one()
    assert send(started, b"x" * len(MP3)) == 200
    assert storage.find_size(key) == len(MP3)

    answer = finish(browser, started)

    assert (answer.status_code, code(answer)) == (422, "file_content_mismatch")
    assert storage.find_size(key) is None
    assert code(finish(browser, started)) == "upload_not_finished"
    assert names(browser) == []


@pytest.mark.parametrize(
    ("content", "expected"),
    [(MP3, {200}), (b"x" * len(MP3), {422, 409})],
    ids=["real", "renamed"],
)
def test_finishing_several_times_at_once_is_safe(
    signed_in: SignedIn, content: bytes, expected: set[int]
) -> None:
    browser = signed_in()
    started = start(browser)
    send(started, content)

    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(lambda _: finish(browser, started), range(6)))

    assert {answer.status_code for answer in answers} == expected
    if content == MP3:
        assert len({answer.json()["uploaded_at"] for answer in answers}) == 1


def test_a_file_of_another_size_is_not_accepted(
    signed_in: SignedIn, storage: S3Storage, database: Engine
) -> None:
    """In case a storage service does not enforce the size in the link."""
    browser = signed_in()
    started = start(browser)
    with Session(database) as db:
        key = db.scalars(select(MediaFile.storage_key)).one()
    storage._client.put_object(Bucket="test", Key=key, Body=MP3 + b"more")

    assert code(finish(browser, started)) == "upload_not_finished"


def test_reading_from_the_storage_holds_no_database_connection(
    signed_in: SignedIn, storage: S3Storage, database: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    in_use = 0
    seen: list[int] = []

    def count(change: int) -> Callable[..., None]:
        def on_event(*_: object) -> None:
            nonlocal in_use
            in_use += change

        return on_event

    browser = signed_in()
    started = start(browser)
    send(started, MP3)
    event.listen(database, "checkout", count(1))
    event.listen(database, "checkin", count(-1))
    find_size = storage.find_size

    def watched(key: str) -> int | None:
        seen.append(in_use)
        return find_size(key)

    monkeypatch.setattr(storage, "find_size", watched)

    assert finish(browser, started).is_success
    assert seen == [0]


def test_the_storage_accepts_only_the_announced_size(signed_in: SignedIn) -> None:
    browser = signed_in()
    started = start(browser)

    assert send(started, MP3 + b"more") == 403

    unfinished = finish(browser, started)
    assert (unfinished.status_code, code(unfinished)) == (409, "upload_not_finished")


def test_a_checked_file_cannot_be_swapped(signed_in: SignedIn) -> None:
    browser = signed_in()
    started = start(browser)
    assert send(started, MP3) == 200
    assert finish(browser, started).is_success

    assert send(started, b"x" * len(MP3)) == 412
    assert send(started, b"x" * len(MP3), without="If-None-Match") == 403


def test_a_storage_outage_is_explained(signed_in: SignedIn) -> None:
    browser = signed_in()
    started = start(browser)
    broken = Settings().model_copy(update={"s3_endpoint_url": "http://127.0.0.1:9"})
    browser.app.dependency_overrides[get_storage] = lambda: S3Storage(broken)  # type: ignore[attr-defined]

    answer = finish(browser, started)

    assert (answer.status_code, code(answer)) == (503, "storage_unavailable")
