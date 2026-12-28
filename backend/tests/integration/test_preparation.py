"""Uses real recordings, made with FFmpeg, and the real storage service."""

import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from functools import partial
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.storage import S3Storage
from app.modules.jobs.models import Job
from app.modules.jobs.service import Handler, run_next
from app.modules.media import preparation, removal
from app.modules.media.models import MediaFile
from tests.integration.conftest import TEST_BUCKET, SignedIn
from tests.integration.uploads import finish, send, start

TONE = ("-f", "lavfi", "-i", "sine=frequency=440:duration=3")
PICTURE = ("-f", "lavfi", "-i", "testsrc=duration=3:size=64x64:rate=5")


def record(folder: Path, name: str, *arguments: str) -> bytes:
    path = folder / name
    subprocess.run(  # noqa: S603
        ["ffmpeg", "-v", "error", *arguments, "-y", str(path)],  # noqa: S607
        check=True,
    )
    return path.read_bytes()


def check(
    signed_in: SignedIn, database: Engine, storage: S3Storage, name: str, content: bytes, limit: int
) -> tuple[dict[str, object], MediaFile]:
    """Upload a file, let the worker check it, and return how the user and the database see it."""
    browser = signed_in()
    started = start(browser, name, len(content))
    assert send(started, content) == 200
    assert finish(browser, started).json()["status"] == "checking"

    assert run_next(database, handlers(database, storage, limit))
    assert not run_next(database, handlers(database, storage, limit))

    with Session(database) as db:
        assert db.scalars(select(Job)).all() == []
        file = db.scalars(select(MediaFile)).one()
    return browser.get("/api/v1/files").json()["items"][0], file


def handlers(database: Engine, storage: S3Storage, limit: int = 7200) -> dict[str, Handler]:
    settings = Settings().model_copy(update={"max_audio_duration_seconds": limit})
    return {
        preparation.JOB_KIND: Handler(
            run=partial(preparation.prepare, database, storage, settings),
            give_up=partial(preparation.give_up, database),
        )
    }


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("talk.mp3", TONE),
        ("talk.wav", TONE),
        ("talk.m4a", TONE),
        ("talk.flac", TONE),
        ("talk.ogg", (*TONE, "-c:a", "libopus")),
        ("talk.mp4", (*PICTURE, *TONE)),
        ("talk.mov", (*PICTURE, *TONE)),
        # Like a recording made in a browser, which does not say how long it is.
        ("talk.webm", (*TONE, "-c:a", "libopus", "-f", "webm", "-live", "1")),
    ],
)
def test_every_type_gets_its_length_and_a_compact_copy(
    signed_in: SignedIn,
    database: Engine,
    storage: S3Storage,
    tmp_path: Path,
    name: str,
    arguments: tuple[str, ...],
) -> None:
    content = record(tmp_path, name, *arguments)

    shown, file = check(signed_in, database, storage, name, content, limit=3)

    assert (shown["status"], shown["problem"]) == ("ready", None)
    assert shown["duration_seconds"] == pytest.approx(3, abs=0.15)
    assert storage.find_size(file.storage_key) == len(content)
    assert file.prepared_key is not None
    copy = tmp_path / "copy"
    storage.download(file.prepared_key, copy)
    probe = ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(copy)]
    streams = json.loads(subprocess.check_output(probe))["streams"]  # noqa: S603
    assert [(s["codec_name"], s["channels"]) for s in streams] == [("aac", 1)]


@pytest.mark.parametrize(
    ("name", "arguments", "limit", "problem"),
    [
        ("long.mp3", TONE, 1, "This recording is too long. The limit is 1 second."),
        ("silent.mp4", PICTURE, 60, "This file has no sound, so there is nothing to transcribe."),
        ("broken.mp4", None, 60, "We could not read this file. It may be damaged."),
    ],
)
def test_unusable_files_are_refused_with_the_reason(
    signed_in: SignedIn,
    database: Engine,
    storage: S3Storage,
    tmp_path: Path,
    name: str,
    arguments: tuple[str, ...] | None,
    limit: int,
    problem: str,
) -> None:
    content = record(tmp_path, name, *arguments) if arguments else b"\0\0\0\x20ftypisom" * 50

    shown, file = check(signed_in, database, storage, name, content, limit)

    assert (shown["status"], shown["problem"]) == ("refused", problem)
    assert shown["duration_seconds"] is None
    kept = len(content) if "damaged" in problem else None
    assert storage.find_size(file.storage_key) == kept
    assert file.prepared_key is None


def test_an_outage_is_not_blamed_on_the_file(
    signed_in: SignedIn, database: Engine, storage: S3Storage
) -> None:
    browser = signed_in()
    started = start(browser)
    send(started, b"ID3" + b"\0" * 97)
    finish(browser, started)
    broken = S3Storage(Settings().model_copy(update={"s3_endpoint_url": "http://127.0.0.1:9"}))

    assert run_next(database, handlers(database, broken))

    assert browser.get("/api/v1/files").json()["items"][0]["status"] == "checking"
    with Session(database) as db:
        assert db.scalars(select(Job)).one().attempts == 1


@pytest.mark.parametrize("signal_number", [signal.SIGTERM, signal.SIGKILL])
def test_a_check_is_completed_once_after_the_worker_was_stopped(
    signed_in: SignedIn,
    database: Engine,
    storage: S3Storage,
    tmp_path: Path,
    signal_number: signal.Signals,
) -> None:
    """The real worker, as a process of its own, stopped in the middle of a long recording."""
    content = record(tmp_path, "long.mp3", "-f", "lavfi", "-i", "sine=duration=600", "-b:a", "32k")
    browser = signed_in()
    started = start(browser, "long.mp3", len(content))
    send(started, content)
    finish(browser, started)
    environment = {
        **os.environ,
        "POSTGRES_DB": str(database.url.database),
        "S3_BUCKET": TEST_BUCKET,
        "TMPDIR": str(tmp_path),
    }

    def worker() -> subprocess.Popen[bytes]:
        command = [sys.executable, "-m", "app.workers.main"]
        return subprocess.Popen(command, env=environment)  # noqa: S603

    def wait_until(condition: Callable[[], bool]) -> None:
        deadline = time.monotonic() + 60
        while not condition():
            assert time.monotonic() < deadline, "waited too long"
            time.sleep(0.02)

    def status() -> object:
        return browser.get("/api/v1/files").json()["items"][0]["status"]

    def jobs() -> int:
        with Session(database) as db:
            return len(db.scalars(select(Job)).all())

    first = worker()
    wait_until(lambda: any(tmp_path.glob("worker-files-*/prepared")))
    first.send_signal(signal_number)
    first.wait(timeout=10)
    assert status() == "checking"

    second = worker()
    try:
        # The job is removed just after the result is saved.
        wait_until(lambda: jobs() == 0)
    finally:
        second.send_signal(signal.SIGTERM)
        assert second.wait(timeout=10) == 0
    assert status() == "ready"
    assert list(tmp_path.glob("worker-files-*")) == []


def test_a_ready_file_can_be_played_and_downloaded(
    signed_in: SignedIn, database: Engine, storage: S3Storage, tmp_path: Path
) -> None:
    content = record(tmp_path, "talk.mp3", *TONE)
    browser = signed_in()
    started = start(browser, "Jörg; 1.mp3", len(content))
    send(started, content)
    finish(browser, started)
    url = f"/api/v1/files/{started.json()['id']}/links"
    assert browser.get(url).json() == dict.fromkeys(["sound_url", "video_url", "download_url"])

    run_next(database, handlers(database, storage))

    links = browser.get(url).json()
    part = urllib.request.Request(links["sound_url"], headers={"Range": "bytes=4-7"})  # noqa: S310
    with urllib.request.urlopen(part) as reply:  # noqa: S310
        # A player needs both to jump to any place in the recording.
        assert (reply.status, reply.headers["Content-Type"]) == (206, "audio/mp4")
        assert reply.read() == b"ftyp"
    with urllib.request.urlopen(links["download_url"]) as reply:  # noqa: S310
        name = "attachment; filename*=UTF-8''J%C3%B6rg%3B%201.mp3"
        assert reply.headers["Content-Disposition"] == name
        assert reply.read() == content
    assert links["video_url"] is None


def test_a_video_can_be_watched(
    signed_in: SignedIn, database: Engine, storage: S3Storage, tmp_path: Path
) -> None:
    content = record(tmp_path, "talk.mp4", *PICTURE, *TONE)
    browser = signed_in()
    started = start(browser, "talk.mp4", len(content))
    send(started, content)
    finish(browser, started)
    run_next(database, handlers(database, storage))

    links = browser.get(f"/api/v1/files/{started.json()['id']}/links").json()

    with urllib.request.urlopen(links["video_url"]) as reply:  # noqa: S310
        assert reply.headers["Content-Type"] == "video/mp4"
        assert reply.headers["Content-Disposition"] is None
        assert reply.read() == content


def test_deleting_during_the_check_leaves_nothing_behind(
    signed_in: SignedIn,
    database: Engine,
    storage: S3Storage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = record(tmp_path, "talk.mp3", *TONE)
    browser = signed_in()
    started = start(browser, "talk.mp3", len(content))
    send(started, content)
    finish(browser, started)
    file_id = UUID(started.json()["id"])
    upload = storage.upload

    def delete_first(source: Path, key: str, content_type: str) -> None:
        assert browser.delete(f"/api/v1/files/{file_id}").status_code == 204
        removal.remove(database, storage, file_id)
        upload(source, key, content_type)

    monkeypatch.setattr(storage, "upload", delete_first)
    preparation.prepare(database, storage, Settings(), file_id)

    assert "Contents" not in storage._client.list_objects_v2(Bucket=TEST_BUCKET)


def test_a_large_copy_is_stored_in_one_piece(storage: S3Storage, tmp_path: Path) -> None:
    source = tmp_path / "copy"
    source.write_bytes(bytes(9 * 1024**2))

    storage.upload(source, "prepared/large", "audio/mp4")

    found = storage._client.head_object(Bucket=TEST_BUCKET, Key="prepared/large")
    assert found["ContentLength"] == 9 * 1024**2
    assert "-" not in found["ETag"]  # "-2" would mean two parts
