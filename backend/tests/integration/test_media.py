"""Uses the real database and the real storage service."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, event, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.storage import S3Storage, get_storage
from app.modules.jobs.models import Job
from app.modules.media import removal
from app.modules.media.models import MediaFile
from tests.integration.conftest import TEST_BUCKET, NewBrowser, SignedIn
from tests.integration.uploads import finish, send, start

MP3 = b"ID3" + b"\x00" * 97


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
    assert finished.json()["status"] == "checking"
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
        "max_seconds": 7200,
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

    # 409 only for those that came after the refused file was deleted.
    assert {answer.status_code for answer in answers} <= expected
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
    storage._client.put_object(Bucket=TEST_BUCKET, Key=key, Body=MP3 + b"more")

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


def test_files_are_numbered_for_each_user(signed_in: SignedIn) -> None:
    browser, other = signed_in(), signed_in()
    first, second = upload(browser).json(), upload(browser).json()
    assert (first["number"], second["number"], upload(other).json()["number"]) == (1, 2, 1)

    browser.delete(f"/api/v1/files/{second['id']}")

    assert upload(browser).json()["number"] == 3


def test_a_file_can_be_renamed(signed_in: SignedIn) -> None:
    browser = signed_in()
    url = f"/api/v1/files/{upload(browser).json()['id']}"

    renamed = browser.patch(url, json={"title": "  Interview: Jane / part 1 "})

    assert renamed.json()["title"] == "Interview: Jane / part 1"
    assert renamed.json()["original_filename"] == "talk.mp3"
    assert browser.get(url).json() == renamed.json()
    assert code(browser.patch(url, json={"title": " \n "})) == "invalid_title"
    assert browser.get(url).json() == renamed.json()


def test_nobody_can_see_or_change_the_files_of_others(signed_in: SignedIn) -> None:
    owner, other = signed_in(), signed_in()
    url = f"/api/v1/files/{upload(owner).json()['id']}"

    answers = [
        other.get(url),
        other.get(f"{url}/links"),
        other.patch(url, json={"title": "mine"}),
        other.delete(url),
    ]

    assert [code(answer) for answer in answers] == ["file_not_found"] * 4
    assert owner.get(url).json()["title"] == "talk.mp3"


def test_a_deleted_file_disappears_at_once_and_from_the_storage(
    signed_in: SignedIn, storage: S3Storage, database: Engine
) -> None:
    browser = signed_in()
    started = start(browser)
    send(started, MP3)
    finish(browser, started)
    url = f"/api/v1/files/{started.json()['id']}"
    with Session(database) as db:
        file = db.scalars(select(MediaFile)).one()
    key, copy = file.storage_key, removal.prepared_key(file.storage_key)
    storage._client.put_object(Bucket=TEST_BUCKET, Key=copy, Body=b"copy")

    assert browser.delete(url).status_code == 204

    assert names(browser) == []
    later = [browser.get(url), browser.delete(url), finish(browser, started)]
    assert [answer.status_code for answer in later] == [404, 404, 404]
    removal.remove(database, storage, file.id)
    assert (storage.find_size(key), storage.find_size(copy)) == (None, None)

    # The link for uploading works again now, so the file is removed once more when it cannot.
    assert send(started, MP3) == 200
    with Session(database) as db:
        final = db.scalars(select(Job).where(Job.kind == removal.REMOVE_FINALLY)).one()
        assert final.run_after > datetime.now(UTC) + timedelta(hours=12)
    removal.remove_finally(database, storage, file.id)
    assert storage.find_size(key) is None
    with Session(database) as db:
        assert db.scalars(select(MediaFile)).all() == []


def test_an_upload_can_be_cancelled(signed_in: SignedIn) -> None:
    browser = signed_in()
    started = start(browser)

    assert browser.delete(f"/api/v1/files/{started.json()['id']}").status_code == 204

    assert finish(browser, started).status_code == 404
