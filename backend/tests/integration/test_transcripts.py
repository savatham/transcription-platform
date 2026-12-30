"""The real database, queue and storage, with a stand-in for the speech-to-text engine."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.integrations.asr.base import AsrResult, CannotTranscribe, Segment, Word
from app.integrations.storage import S3Storage
from app.modules.jobs.models import Job
from app.modules.jobs.service import MAXIMUM_ATTEMPTS, Handler, StopWorker, run_next
from app.modules.media.models import FileStatus, MediaFile
from app.modules.transcripts import repository, service, transcribing
from app.modules.transcripts.models import Paragraph, Transcription, TranscriptSegment
from app.workers.main import create_handlers
from tests.integration.conftest import SignedIn
from tests.integration.uploads import start

HELLO = Segment(1, "Hello there.", 0.5, 1.5, [Word("Hello", 0.5, 1.0), Word("there.", 1.0, 1.5)])
REPLY = Segment(2, "Hi!", 2.0, 2.4, [Word("Hi!", 2.0, 2.4)])


class ScriptedEngine:
    """Answers with two sentences, after doing whatever the test wants to happen meanwhile."""

    name = "test"

    def __init__(self, meanwhile: Callable[[], object] = lambda: None) -> None:
        self.meanwhile = meanwhile
        self.calls = 0

    def transcribe(self, audio: Path, seconds: float) -> AsrResult:
        assert audio.read_bytes() == b"sound"
        assert seconds == 12.5
        self.calls += 1
        self.meanwhile()
        return AsrResult("en", [HELLO, REPLY], audio_seconds=12.4)


def fail_with(error: BaseException) -> Callable[[], object]:
    def fail() -> None:
        raise error

    return fail


@pytest.fixture
def browser(signed_in: SignedIn) -> Iterator[TestClient]:
    with signed_in() as browser:
        yield browser


@pytest.fixture
def add_file(database: Engine, storage: S3Storage, tmp_path: Path) -> Callable[[TestClient], str]:
    """Add a file that has passed its checks."""

    def add(browser: TestClient) -> str:
        id = str(start(browser).json()["id"])
        sound = tmp_path / "sound"
        sound.write_bytes(b"sound")
        storage.upload(sound, f"prepared/{id}", "audio/mp4")
        with Session(database) as db:
            file = db.get_one(MediaFile, UUID(id))
            file.status, file.uploaded_at = FileStatus.READY, datetime.now(UTC)
            file.number = db.scalars(select(func.count()).select_from(MediaFile)).one()
            file.prepared_key, file.duration_seconds = f"prepared/{id}", 12.5
            db.commit()
        return id

    return add


def work(database: Engine, storage: S3Storage, asr: ScriptedEngine) -> bool:
    handler = Handler(
        run=partial(transcribing.transcribe, database, storage, asr),
        give_up=partial(transcribing.give_up, database),
    )
    return run_next(database, {transcribing.JOB_KIND: handler})


def url(id: str) -> str:
    return f"/api/v1/files/{id}/transcription"


def count(database: Engine, table: type) -> int:
    with Session(database) as db:
        return db.scalars(select(func.count()).select_from(table)).one()


def test_a_transcript_can_be_read_once_it_is_done(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine, storage: S3Storage
) -> None:
    id, other = add_file(browser), add_file(browser)
    assert browser.get(url(id)).json()["error"]["code"] == "transcription_not_found"

    started = browser.post(url(id))

    assert started.status_code == 202
    assert started.json() == {"file_id": id, "status": "queued", "problem": None}
    seen: list[object] = []
    asr = ScriptedEngine(meanwhile=lambda: seen.append(browser.get(url(id)).json()["status"]))
    assert work(database, storage, asr)
    assert seen == ["processing"]
    done = browser.get(url(id)).json()
    assert (done["status"], done["is_test"], done["is_edited"]) == ("transcribed", False, False)
    ids = [segment.pop("id") for segment in done["segments"]]
    assert len(set(ids)) == 2
    assert done["segments"] == [
        {
            "version": 0,
            "speaker": 1,
            "text": "Hello there.",
            "start_seconds": 0.5,
            "end_seconds": 1.5,
            "words": [
                {"text": "Hello", "start": 0.5, "end": 1.0},
                {"text": "there.", "start": 1.0, "end": 1.5},
            ],
        },
        {
            "version": 0,
            "speaker": 2,
            "text": "Hi!",
            "start_seconds": 2.0,
            "end_seconds": 2.4,
            "words": [{"text": "Hi!", "start": 2.0, "end": 2.4}],
        },
    ]
    listed = browser.get("/api/v1/transcriptions", params={"file_id": [id, other]}).json()
    assert listed["items"] == [{"file_id": id, "status": "transcribed", "problem": None}]


def test_the_seconds_that_the_engine_charged_for_are_kept(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine, storage: S3Storage
) -> None:
    browser.post(url(add_file(browser)))

    work(database, storage, ScriptedEngine())

    with Session(database) as db:
        found = db.scalars(select(Transcription)).one()
    assert (found.engine, found.language, found.audio_seconds) == ("test", "en", 12.4)


def test_a_paid_result_survives_a_short_database_outage(
    browser: TestClient,
    add_file: Callable[[TestClient], str],
    database: Engine,
    storage: S3Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    id = add_file(browser)
    browser.post(url(id))
    monkeypatch.setattr(transcribing, "SAVE_AGAIN_AFTER_SECONDS", (0, 0))
    add_segments, failures = repository.add_segments, iter([True, True])

    def fail_twice(db: Session, segments: list[TranscriptSegment]) -> None:
        if next(failures, False):
            raise OperationalError("", {}, Exception())
        add_segments(db, segments)

    monkeypatch.setattr(repository, "add_segments", fail_twice)
    asr = ScriptedEngine()

    assert work(database, storage, asr)

    assert browser.get(url(id)).json()["status"] == "transcribed"
    assert asr.calls == 1


def test_starting_twice_at_once_makes_one_transcription(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine, storage: S3Storage
) -> None:
    id = add_file(browser)

    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(lambda _: browser.post(url(id)), range(8)))

    assert [answer.status_code for answer in answers] == [202] * 8
    asr = ScriptedEngine()
    while work(database, storage, asr):
        pass
    assert browser.post(url(id)).json()["status"] == "transcribed"  # still the same one
    assert not work(database, storage, asr)
    assert asr.calls == 1


def test_a_permanent_failure_is_shown_at_once_and_can_be_tried_again(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine, storage: S3Storage
) -> None:
    id = add_file(browser)
    browser.post(url(id))
    assert work(database, storage, ScriptedEngine(fail_with(CannotTranscribe("Too noisy."))))
    failed = browser.get(url(id)).json()
    assert (failed["status"], failed["problem"]) == ("failed", "Too noisy.")
    assert count(database, Job) == 0

    assert browser.post(url(id)).json() == {"file_id": id, "status": "queued", "problem": None}

    assert work(database, storage, ScriptedEngine())
    assert browser.get(url(id)).json()["status"] == "transcribed"


def test_a_temporary_failure_is_repeated_before_the_user_is_told(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine, storage: S3Storage
) -> None:
    id = add_file(browser)
    browser.post(url(id))
    asr = ScriptedEngine(fail_with(RuntimeError("secret detail")))
    for _ in range(MAXIMUM_ATTEMPTS):
        assert browser.get(url(id)).json()["status"] in ("queued", "processing")
        with Session(database) as db:
            db.execute(update(Job).values(run_after=datetime.now(UTC)))
            db.commit()
        assert work(database, storage, asr)

    assert asr.calls == MAXIMUM_ATTEMPTS
    assert browser.get(url(id)).json()["status"] == "failed"
    assert "secret" not in browser.get(url(id)).text


def test_trying_again_while_the_last_job_is_ending_is_not_lost(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine
) -> None:
    """The worker is about to delete the old job. A new one must not be mistaken for it."""
    id = add_file(browser)
    browser.post(url(id))
    with Session(database) as db:
        transcription = db.scalars(select(Transcription)).one()
    transcribing.give_up(database, transcription.id)

    answer = browser.post(url(id))

    assert (answer.status_code, answer.json()["error"]["code"]) == (
        409,
        "transcription_still_ending",
    )
    assert browser.get(url(id)).json()["status"] == "failed"


def test_a_stopped_worker_leaves_the_work_to_the_next_one(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine, storage: S3Storage
) -> None:
    id = add_file(browser)
    browser.post(url(id))
    with pytest.raises(StopWorker):
        work(database, storage, ScriptedEngine(fail_with(StopWorker())))
    assert browser.get(url(id)).json()["status"] == "processing"

    assert work(database, storage, ScriptedEngine())

    assert browser.get(url(id)).json()["status"] == "transcribed"
    assert count(database, TranscriptSegment) == 2


def test_a_repeated_job_does_not_transcribe_again(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine, storage: S3Storage
) -> None:
    """As when the worker dies between saving the result and deleting the job."""
    id = add_file(browser)
    browser.post(url(id))
    asr = ScriptedEngine()
    with Session(database) as db:
        transcription_id = db.scalars(select(Transcription.id)).one()

    transcribing.transcribe(database, storage, asr, transcription_id)
    transcribing.transcribe(database, storage, asr, transcription_id)

    assert asr.calls == 1
    assert count(database, TranscriptSegment) == 2


@pytest.mark.parametrize("when", ["during", "after"])
def test_deleting_the_file_deletes_the_text(
    browser: TestClient,
    add_file: Callable[[TestClient], str],
    database: Engine,
    storage: S3Storage,
    when: str,
) -> None:
    id = add_file(browser)
    browser.post(url(id))

    def delete() -> None:
        assert browser.delete(f"/api/v1/files/{id}").status_code == 204

    assert work(database, storage, ScriptedEngine(delete if when == "during" else lambda: None))
    if when == "after":
        delete()

    assert browser.get(url(id)).status_code == 404
    assert browser.post(url(id)).status_code == 404
    listed = browser.get("/api/v1/transcriptions", params={"file_id": [id]}).json()
    assert listed["items"] == []
    assert count(database, TranscriptSegment) == (0 if when == "during" else 2)
    while run_next(database, create_handlers(database, storage, ScriptedEngine(), Settings())):
        pass
    assert (count(database, Transcription), count(database, TranscriptSegment)) == (0, 0)


def test_another_users_transcript_does_not_exist(
    signed_in: SignedIn,
    add_file: Callable[[TestClient], str],
    database: Engine,
    storage: S3Storage,
) -> None:
    owner, stranger = signed_in(), signed_in()
    id = add_file(owner)
    owner.post(url(id))
    work(database, storage, ScriptedEngine())

    change = {"changed": [], "removed": [], "names": {"1": "Mine"}, "version": 1}
    for method, rest in (
        ("GET", ""),
        ("POST", ""),
        ("GET", "/document?format=txt"),
        ("PUT", "/segments"),
        ("PUT", "/speakers"),
        ("DELETE", "/edits"),
    ):
        body = change if method == "PUT" else None
        theirs = stranger.request(method, url(id) + rest, json=body)
        unknown = stranger.request(method, url(str(uuid4())) + rest, json=body)
        assert theirs.status_code == unknown.status_code == 404
        assert theirs.json()["error"]["code"] == unknown.json()["error"]["code"]
    listed = stranger.get("/api/v1/transcriptions", params={"file_id": [id]}).json()
    assert listed["items"] == []


def test_a_transcript_can_be_downloaded(
    browser: TestClient,
    add_file: Callable[[TestClient], str],
    database: Engine,
    storage: S3Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    id = add_file(browser)
    address = f"{url(id)}/document"
    assert browser.get(address, params={"format": "pdf"}).status_code == 404
    browser.post(url(id))
    early = browser.get(address, params={"format": "pdf"})
    assert (early.status_code, early.json()["error"]["code"]) == (409, "transcript_not_ready")
    work(database, storage, ScriptedEngine())
    browser.patch(f"/api/v1/files/{id}", json={"title": "Jörg: part 1/2.MP3"})

    starts = {"txt": "Jörg: part 1/2.MP3\n".encode(), "docx": b"PK", "pdf": b"%PDF"}
    for format, start_of_file in starts.items():
        answer = browser.get(address, params={"format": format})
        assert answer.status_code == 200
        assert answer.content.startswith(start_of_file)
        name = f"J%C3%B6rg-%20part%201-2.{format}"
        assert answer.headers["Content-Disposition"] == f"attachment; filename*=UTF-8''{name}"

    plain = {"format": "txt", "speakers": "false", "times": "false"}
    lines = browser.get(address, params=plain).text.split("\n\n")
    assert lines[1:] == ["Hello there.", "Hi!\n"]
    assert browser.get(address, params={"format": "exe"}).status_code == 422

    monkeypatch.setattr(service, "_WAIT_SECONDS", 0.01)
    with service._writing, service._writing:
        busy = browser.get(address, params=plain)
    assert (busy.status_code, busy.json()["error"]["code"]) == (503, "too_many_downloads")
    assert browser.get(address, params=plain).status_code == 200


@pytest.fixture
def transcribed(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine, storage: S3Storage
) -> str:
    """The address of a finished transcript."""
    address = url(add_file(browser))
    browser.post(address)
    work(database, storage, ScriptedEngine())
    return address


def said(text: str) -> list[dict[str, object]]:
    return [{"text": word} for word in text.split()]


def paragraphs(browser: TestClient, address: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = browser.get(address).json()["segments"]
    return found


def texts(browser: TestClient, address: str) -> list[str]:
    return [paragraph["text"] for paragraph in paragraphs(browser, address)]


def save(
    browser: TestClient,
    address: str,
    changed: list[dict[str, Any]],
    removed: list[dict[str, Any]] | None = None,
) -> Any:
    keys = ("id", "version", "after", "speaker", "words")
    body = [{key: item[key] for key in keys if key in item} for item in changed]
    gone = [{"id": item["id"], "version": item["version"]} for item in removed or []]
    return browser.put(f"{address}/segments", json={"changed": body, "removed": gone})


def correct(browser: TestClient, address: str, text: str, version: int) -> Any:
    """Type a new text into the first paragraph."""
    first = paragraphs(browser, address)[0]
    return save(browser, address, [{**first, "version": version, "words": said(text)}])


def code(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["error"]["code"]


def test_the_text_can_be_corrected_and_restored(browser: TestClient, transcribed: str) -> None:
    first, second = original = paragraphs(browser, transcribed)

    words = [first["words"][0], {"text": " every\x00one. "}]
    saved = save(browser, transcribed, [{**first, "words": words}])

    assert saved.status_code == 200
    corrected = {
        **first,
        "version": 1,
        "text": "Hello everyone.",
        "words": [
            {"text": "Hello", "start": 0.5, "end": 1.0},
            {"text": "everyone.", "start": 1.0, "end": 1.5},
        ],
    }
    assert saved.json() == {"text_version": 1, "changed": [corrected], "removed": []}
    assert paragraphs(browser, transcribed) == [corrected, second]
    assert browser.get(transcribed).json()["is_edited"]
    document = browser.get(f"{transcribed}/document", params={"format": "txt"}).text
    assert "Hello everyone." in document
    assert "there" not in document

    assert [browser.delete(f"{transcribed}/edits").status_code for _ in range(2)] == [204, 204]
    assert paragraphs(browser, transcribed) == [{**item, "version": 3} for item in original]
    restored = browser.get(transcribed).json()
    assert (restored["is_edited"], restored["text_version"]) == (False, 3)


def test_a_paragraph_can_be_split_and_joined_again(browser: TestClient, transcribed: str) -> None:
    first, second = paragraphs(browser, transcribed)
    hello, there = first["words"]
    new = {"id": str(uuid4()), "version": None, "after": first["id"], "speaker": 3}

    split = save(browser, transcribed, [{**first, "words": [hello]}, {**new, "words": [there]}])

    assert split.status_code == 200
    one, two, three = paragraphs(browser, transcribed)
    assert (one["words"], one["end_seconds"]) == ([hello], 1.0)
    assert (two["id"], two["speaker"], two["words"]) == (new["id"], 3, [there])
    assert (two["start_seconds"], two["end_seconds"]) == (1.0, 1.5)
    assert three == second
    speakers = browser.get(transcribed).json()["speakers"]["items"]
    assert [speaker["number"] for speaker in speakers] == [1, 2, 3]

    joined = save(browser, transcribed, [{**one, "words": [hello, there]}], [two])

    assert joined.json()["removed"] == [{"id": two["id"], "version": 2}]
    assert texts(browser, transcribed) == ["Hello there.", "Hi!"]

    # Undo in the browser brings the same paragraph back.
    again = {**new, "version": 2, "words": [there]}
    assert save(browser, transcribed, [{**one, "version": 2}, again]).status_code == 200
    assert texts(browser, transcribed) == ["Hello", "there.", "Hi!"]


def test_new_paragraphs_go_where_they_were_added(browser: TestClient, transcribed: str) -> None:
    ids = [str(uuid4()) for _ in range(3)]
    afters = [None, ids[0], paragraphs(browser, transcribed)[1]["id"]]
    added = [
        {"id": id, "version": None, "after": after, "speaker": 1, "words": said(f"New {number}.")}
        for number, (id, after) in enumerate(zip(ids, afters, strict=True))
    ]

    assert save(browser, transcribed, added).status_code == 200

    assert texts(browser, transcribed) == ["New 0.", "New 1.", "Hello there.", "Hi!", "New 2."]
    for paragraph in paragraphs(browser, transcribed):
        assert 0 <= paragraph["start_seconds"] <= paragraph["end_seconds"]
    lost = {**added[0], "id": str(uuid4()), "after": str(uuid4())}
    assert code(save(browser, transcribed, [lost])) == (409, "text_changed")


def test_an_older_tab_does_not_overwrite_newer_text(browser: TestClient, transcribed: str) -> None:
    first, second = paragraphs(browser, transcribed)
    assert correct(browser, transcribed, "Newer.", 0).json()["changed"][0]["version"] == 1

    assert code(correct(browser, transcribed, "Older.", 0)) == (409, "text_changed")
    assert code(save(browser, transcribed, [], [first])) == (409, "text_changed")
    # Nothing of a refused change is saved, not even what would have been fine.
    both = [{**first, "words": said("Older.")}, {**second, "words": said("Fine.")}]
    assert code(save(browser, transcribed, both)) == (409, "text_changed")
    assert texts(browser, transcribed) == ["Newer.", "Hi!"]
    # Another paragraph can be changed at the same time.
    assert save(browser, transcribed, [{**second, "words": said("Fine.")}]).status_code == 200


def test_an_older_tab_is_noticed_after_restoring(browser: TestClient, transcribed: str) -> None:
    correct(browser, transcribed, "First.", 0)
    browser.delete(f"{transcribed}/edits")
    assert code(correct(browser, transcribed, "Older.", 1)) == (409, "text_changed")

    # Nor may a save arrive late that was meant for the text before.
    assert code(correct(browser, transcribed, "First.", 0)) == (409, "text_changed")

    assert correct(browser, transcribed, "Second.", 2).status_code == 200

    assert code(correct(browser, transcribed, "Older.", 1)) == (409, "text_changed")
    assert texts(browser, transcribed)[0] == "Second."


def test_a_first_correction_that_arrives_after_restoring_is_refused(
    browser: TestClient, transcribed: str
) -> None:
    browser.delete(f"{transcribed}/edits")

    assert code(correct(browser, transcribed, "Late.", 0)) == (409, "text_changed")


def test_a_change_can_be_sent_again(browser: TestClient, transcribed: str) -> None:
    """As when the answer to the first one got lost."""
    first, second = paragraphs(browser, transcribed)
    new = {"id": str(uuid4()), "version": None, "after": first["id"], "speaker": 1}
    changed = [{**first, "words": said("Hello.")}, {**new, "words": said("There.")}]
    answer = save(browser, transcribed, changed, [second]).json()

    again = save(browser, transcribed, changed, [second])

    assert (again.status_code, again.json()) == (200, answer)
    assert texts(browser, transcribed) == ["Hello.", "There."]


def test_half_of_a_repeated_change_is_refused(browser: TestClient, transcribed: str) -> None:
    """Two tabs that split at the same place must not leave the second half twice."""
    first = paragraphs(browser, transcribed)[0]
    hello, there = first["words"]

    def split() -> Any:
        new = {"id": str(uuid4()), "version": None, "after": first["id"], "speaker": 1}
        changed = [{**first, "words": [hello]}, {**new, "words": [there]}]
        return save(browser, transcribed, changed)

    assert split().status_code == 200
    assert code(split()) == (409, "text_changed")
    assert texts(browser, transcribed) == ["Hello", "there.", "Hi!"]


def test_saving_from_two_tabs_at_once_keeps_one(browser: TestClient, transcribed: str) -> None:
    with ThreadPoolExecutor() as pool:
        ideas = [f"Text {number}." for number in range(6)]
        answers = list(pool.map(lambda text: correct(browser, transcribed, text, 0), ideas))

    assert sorted(answer.status_code for answer in answers) == [200, *[409] * 5]


def test_an_emptied_paragraph_is_left_out_of_the_file(
    browser: TestClient, transcribed: str
) -> None:
    emptied = correct(browser, transcribed, "", 0).json()["changed"][0]

    assert (emptied["text"], emptied["words"]) == ("", [])
    text = browser.get(f"{transcribed}/document", params={"format": "txt"}).text
    assert "Speaker 1" not in text
    assert "Hi!" in text


def test_the_last_paragraph_cannot_be_removed(browser: TestClient, transcribed: str) -> None:
    everything = paragraphs(browser, transcribed)

    assert save(browser, transcribed, [], everything).status_code == 409

    assert paragraphs(browser, transcribed) == everything


@pytest.mark.parametrize(
    "wrong",
    [
        {"words": said("a" * 20_002)},
        {"words": [{"text": "a", "start": -1, "end": 2}]},
        {"speaker": 0},
    ],
)
def test_what_makes_no_sense_is_refused(
    browser: TestClient, transcribed: str, wrong: dict[str, object]
) -> None:
    first = paragraphs(browser, transcribed)[0]

    assert save(browser, transcribed, [{**first, **wrong}]).status_code == 422


def test_it_is_known_who_changed_what(
    browser: TestClient, transcribed: str, database: Engine
) -> None:
    correct(browser, transcribed, "Changed.", 0)

    with Session(database) as db:
        owner = db.scalars(select(MediaFile.owner_id)).one()
        rows = db.scalars(select(Paragraph).order_by(Paragraph.position)).all()
        heard = db.scalars(select(TranscriptSegment).order_by(TranscriptSegment.position)).all()
    assert [row.changed_by for row in rows] == [owner, None]
    assert heard[0].text == "Hello there."


def rename(browser: TestClient, address: str, names: dict[int, str | None], version: int) -> Any:
    return browser.put(f"{address}/speakers", json={"names": names, "version": version})


def names_in(browser: TestClient, address: str) -> list[str | None]:
    return [speaker["name"] for speaker in browser.get(address).json()["speakers"]["items"]]


def test_a_speaker_can_be_named_and_restored(browser: TestClient, transcribed: str) -> None:
    original = browser.get(transcribed).json()
    unnamed = [{"number": 1, "name": None}, {"number": 2, "name": None}]
    assert original["speakers"] == {"version": 1, "items": unnamed}

    saved = rename(browser, transcribed, {1: "  Anna \n Berg\x00 "}, 1)

    assert saved.status_code == 200
    assert saved.json() == {
        "version": 2,
        "items": [{"number": 1, "name": "Anna Berg"}, {"number": 2, "name": None}],
    }
    renamed = {**original, "is_edited": True, "speakers": saved.json()}
    assert browser.get(transcribed).json() == renamed
    document = browser.get(f"{transcribed}/document", params={"format": "txt"}).text
    assert "Anna Berg  0:00\nHello there." in document
    assert "Speaker 2  0:02\nHi!" in document

    for _ in range(2):
        assert browser.delete(f"{transcribed}/edits").status_code == 204
    assert browser.get(transcribed).json()["speakers"] == {"version": 3, "items": unnamed}


def test_a_name_can_be_taken_away_again(browser: TestClient, transcribed: str) -> None:
    rename(browser, transcribed, {1: "Anna", 2: "David"}, 1)

    assert rename(browser, transcribed, {1: None}, 2).status_code == 200
    assert rename(browser, transcribed, {2: "Speaker 2"}, 3).status_code == 200

    assert names_in(browser, transcribed) == [None, None]


def test_an_older_tab_does_not_overwrite_newer_names(browser: TestClient, transcribed: str) -> None:
    assert rename(browser, transcribed, {1: "Anna"}, 1).json()["version"] == 2

    older = rename(browser, transcribed, {1: "Hannah"}, 1)
    assert (older.status_code, older.json()["error"]["code"]) == (409, "speakers_changed")
    # The answer to the first save got lost, and the same tab sends it again.
    again = rename(browser, transcribed, {1: "Anna"}, 1)
    assert (again.status_code, again.json()["version"]) == (200, 2)
    assert names_in(browser, transcribed) == ["Anna", None]


def test_renaming_from_two_tabs_at_once_keeps_one(browser: TestClient, transcribed: str) -> None:
    with ThreadPoolExecutor() as pool:
        names = [f"Name {number}" for number in range(6)]
        answers = list(pool.map(lambda name: rename(browser, transcribed, {1: name}, 1), names))

    assert sorted(answer.status_code for answer in answers) == [200, *[409] * 5]


@pytest.mark.parametrize("name", ["", " ", "a" * 61, "ANNA", "speaker 1"])
def test_a_name_that_cannot_be_used_is_refused(
    browser: TestClient, transcribed: str, name: str
) -> None:
    version = 1
    if name == "ANNA":
        version = rename(browser, transcribed, {1: "Anna"}, 1).json()["version"]

    assert rename(browser, transcribed, {2: name}, version).status_code == 422
    assert names_in(browser, transcribed)[1] is None


def test_a_speaker_can_be_named_before_they_have_a_paragraph(
    browser: TestClient, transcribed: str
) -> None:
    """Names and text are saved separately, so the name can arrive first."""
    assert rename(browser, transcribed, {3: "Maria"}, 1).status_code == 200
    assert names_in(browser, transcribed) == [None, None, "Maria"]

    assert rename(browser, transcribed, {3: None}, 2).status_code == 200
    assert names_in(browser, transcribed) == [None, None]


def test_only_checked_files_can_be_transcribed(
    browser: TestClient, add_file: Callable[[TestClient], str], database: Engine
) -> None:
    id = add_file(browser)
    with Session(database) as db:
        db.execute(update(MediaFile).values(status=FileStatus.CHECKING))
        db.commit()

    answer = browser.post(url(id))

    assert (answer.status_code, answer.json()["error"]["code"]) == (409, "file_not_ready")
    assert count(database, Job) == 0
