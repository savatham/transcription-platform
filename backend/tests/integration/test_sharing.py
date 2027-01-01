"""Files used by several people, with the real database."""

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from app.api.contract import render_contract
from app.modules.accounts.models import User
from app.modules.media.models import FileEvent, FileShare, FileStatus, MediaFile
from app.modules.transcripts.models import Transcription, TranscriptionStatus, TranscriptSegment
from tests.integration.conftest import SignedIn
from tests.integration.uploads import start

PARAGRAPH = uuid4()
SHARE = uuid4()


@pytest.fixture
def shared(signed_in: SignedIn, database: Engine) -> "Shared":
    return Shared(signed_in, database)


class Shared:
    """A transcribed video with its owner, a stranger, and the people it is shared with."""

    def __init__(self, signed_in: SignedIn, database: Engine, paragraph: UUID = PARAGRAPH) -> None:
        self.database = database
        self.owner, self.stranger = signed_in(), signed_in()
        self.id = str(start(self.owner, "private name.mp4").json()["id"])
        self.url = f"/api/v1/files/{self.id}"
        with Session(database) as db:
            file = db.get_one(MediaFile, UUID(self.id))
            file.status, file.uploaded_at = FileStatus.READY, datetime.now(UTC)
            file.number, file.title = 1, "Interview"
            file.prepared_key, file.duration_seconds = f"prepared/{self.id}", 60
            transcription = Transcription(
                media_file_id=file.id, status=TranscriptionStatus.TRANSCRIBED, engine="fake"
            )
            db.add(transcription)
            db.flush()
            words = [{"text": "Hello.", "start": 0.5, "end": 1.0}]
            db.add(
                TranscriptSegment(
                    id=paragraph,
                    transcription_id=transcription.id,
                    position=0,
                    speaker=1,
                    text="Hello.",
                    start_seconds=0.5,
                    end_seconds=1.0,
                    words=words,
                )
            )
            db.commit()

    def share(self, email: str, role: str = "viewer", expires_at: str | None = None) -> Any:
        body = {"email": email, "role": role, "expires_at": expires_at}
        return self.owner.post(f"{self.url}/shares", json=body)

    def shares(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = self.owner.get(f"{self.url}/shares").json()["items"]
        return items

    def events(self) -> list[tuple[str, str | None]]:
        with Session(self.database) as db:
            events = db.scalars(select(FileEvent).order_by(FileEvent.created_at))
            return [(event.action, event.role) for event in events]


def email_of(browser: TestClient) -> str:
    return str(browser.get("/api/v1/auth/me").json()["email"])


def code(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["error"]["code"]


# Every route about one file, with an accepted body, and who may use it. The numbers are the answers
# to those who may.
VIEWER, EDITOR, OWNER = ("owner", "editor", "viewer"), ("owner", "editor"), ("owner",)
TEXT = {
    "changed": [{"id": str(PARAGRAPH), "version": 0, "speaker": 1, "words": [{"text": "Bye."}]}],
    "removed": [],
}
ROUTES: dict[tuple[str, str], tuple[tuple[str, ...], int, Any]] = {
    ("GET", ""): (VIEWER, 200, None),
    ("GET", "/links"): (VIEWER, 200, None),
    ("GET", "/transcription"): (VIEWER, 200, None),
    ("PUT", "/transcription/segments"): (EDITOR, 200, TEXT),
    ("PUT", "/transcription/speakers"): (EDITOR, 200, {"names": {"1": "Asha"}, "version": 1}),
    ("GET", "/transcription/document"): (EDITOR, 200, None),
    ("POST", "/transcription"): (OWNER, 202, None),
    ("DELETE", "/transcription/edits"): (OWNER, 204, None),
    ("POST", "/finish"): (OWNER, 200, None),
    ("PATCH", ""): (OWNER, 200, {"title": "Another name"}),
    ("DELETE", ""): (OWNER, 204, None),
    ("GET", "/shares"): (OWNER, 200, None),
    ("POST", "/shares"): (OWNER, 200, {"email": "new@example.com", "role": "viewer"}),
    ("DELETE", "/shares/{share_id}"): (OWNER, 204, None),
    ("GET", "/history"): (OWNER, 200, None),
}


def test_no_route_about_a_file_is_forgotten() -> None:
    paths = json.loads(render_contract())["paths"]
    prefix = "/api/v1/files/{file_id}"
    found = {
        (method.upper(), path.removeprefix(prefix))
        for path, methods in paths.items()
        if path.startswith(prefix)
        for method in methods
    }
    assert found == set(ROUTES)
    # None of these may open a file of somebody else without a share. Only the first three are about
    # files at all, and other tests here cover them.
    others = {path for path in paths if not path.startswith((prefix, "/api/v1/auth/"))}
    assert others == {
        "/api/v1/files",
        "/api/v1/files/shared",
        "/api/v1/transcriptions",
        "/api/v1/files/upload-rules",
        "/api/v1/health",
        "/api/v1/health/ready",
        "/api/v1/minutes",
        "/api/v1/minutes/history",
        "/api/v1/minutes/test-payments",
    }


@pytest.mark.parametrize("person", ["owner", "editor", "viewer", "former editor", "stranger"])
@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_everybody_can_do_only_what_they_may(
    shared: Shared,
    signed_in: SignedIn,
    database: Engine,
    method: str,
    path: str,
    person: str,
) -> None:
    browser = shared.owner if person == "owner" else signed_in()
    if person != "owner":  # everybody may change another file, which must not help them here
        other = Shared(signed_in, database, paragraph=uuid4())
        assert other.share(email_of(browser), "editor").status_code == 200
    if person in ("editor", "viewer", "former editor"):
        answer = shared.share(email_of(browser), person.removeprefix("former "))
        if person == "former editor":
            shared.owner.delete(f"{shared.url}/shares/{answer.json()['id']}")
    allowed, success, body = ROUTES[method, path]
    path = path.format(share_id=SHARE)
    query = "?format=txt" if path.endswith("/document") else ""

    answer = browser.request(method, f"{shared.url}{path}{query}", json=body)

    if person in allowed:
        assert answer.status_code == success
    elif person in ("editor", "viewer"):
        assert code(answer) == (403, "not_allowed")
    else:  # as if the file did not exist
        unknown = f"/api/v1/files/{uuid4()}{path}{query}"
        assert answer.status_code == 404
        assert (
            answer.json()["error"]["code"]
            == (browser.request(method, unknown, json=body).json()["error"]["code"])
        )


def test_a_shared_file_is_found_and_does_not_tell_everything(
    shared: Shared, signed_in: SignedIn
) -> None:
    guest = signed_in()
    until = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    shared.share(f" {email_of(guest).upper()} ", "editor", until)

    for file in (
        guest.get(shared.url).json(),
        guest.get("/api/v1/files/shared").json()["items"][0],
    ):
        assert (file["id"], file["title"], file["access"]) == (shared.id, "Interview", "editor")
        assert file["shared_by"] == email_of(shared.owner)
        assert datetime.fromisoformat(file["shared_until"]) == datetime.fromisoformat(until)
        assert (file["original_filename"], file["number"]) == (None, None)
    links = guest.get(f"{shared.url}/links").json()
    assert links["sound_url"] is not None
    assert (links["video_url"], links["download_url"]) == (None, None)

    assert guest.get("/api/v1/files").json() == {"items": [], "total": 0}
    states = guest.get("/api/v1/transcriptions", params={"file_id": shared.id}).json()["items"]
    assert [state["status"] for state in states] == ["transcribed"]
    mine = shared.owner.get(shared.url).json()
    assert (mine["access"], mine["shared_by"]) == ("owner", None)
    assert mine["original_filename"] == "private name.mp4"
    assert shared.owner.get("/api/v1/files/shared").json()["total"] == 0
    for path in ("files/shared", "transcriptions"):
        answer = shared.stranger.get(f"/api/v1/{path}", params={"file_id": shared.id}).json()
        assert answer["items"] == []


def test_access_ends_by_itself(shared: Shared, signed_in: SignedIn) -> None:
    guest = signed_in()
    until = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    shared.share(email_of(guest), "editor", until)
    assert guest.get(shared.url).status_code == 200

    with Session(shared.database) as db:
        db.execute(update(FileShare).values(expires_at=datetime.now(UTC)))
        db.commit()

    assert code(guest.get(shared.url)) == (404, "file_not_found")
    text = guest.put(f"{shared.url}/transcription/segments", json=TEXT)
    assert code(text) == (404, "transcription_not_found")
    assert guest.get("/api/v1/files/shared").json() == {"items": [], "total": 0}
    assert len(shared.shares()) == 1  # the owner still sees it


def test_an_address_without_an_account_looks_the_same_and_gets_nothing(
    shared: Shared, signed_in: SignedIn
) -> None:
    guest, unknown = signed_in(), f"{uuid4()}@example.com"

    answers = [shared.share(email, "editor") for email in (email_of(guest), unknown)]

    shapes = [{**answer.json(), "id": 0, "email": 0, "created_at": 0} for answer in answers]
    assert [answer.status_code for answer in answers] == [200, 200]
    assert shapes[0] == shapes[1]
    assert [share["email"] for share in shared.shares()] == [email_of(guest), unknown]

    # Signing up later is not enough.
    late = signed_in()
    with Session(shared.database) as db:
        db.execute(update(User).where(User.email == email_of(late)).values(email=unknown))
        db.commit()
    assert late.get(shared.url).status_code == 404
    before = shared.events()
    assert shared.share(unknown, "editor").json() == answers[1].json()
    assert late.get(shared.url).status_code == 200
    assert shared.events() == before  # or the owner could tell


def test_a_role_can_be_changed_and_taken_away(shared: Shared, signed_in: SignedIn) -> None:
    guest = signed_in()
    first = shared.share(email_of(guest), "viewer").json()
    assert shared.share(email_of(guest), "viewer").json() == first
    changed = shared.share(email_of(guest), "editor").json()
    assert changed == {**first, "role": "editor"}
    assert guest.get(shared.url).json()["access"] == "editor"

    for _ in range(2):
        assert shared.owner.delete(f"{shared.url}/shares/{first['id']}").status_code == 204

    assert guest.get(shared.url).status_code == 404
    assert shared.shares() == []
    assert shared.events() == [("shared", "viewer"), ("changed", "editor"), ("removed", "editor")]


def test_only_shares_of_the_file_itself_can_be_removed(shared: Shared) -> None:
    id = shared.share("someone@example.com").json()["id"]
    other = str(start(shared.stranger).json()["id"])
    with Session(shared.database) as db:
        file = db.get_one(MediaFile, UUID(other))
        file.status, file.uploaded_at, file.number = FileStatus.READY, datetime.now(UTC), 1
        db.commit()

    assert shared.stranger.delete(f"/api/v1/files/{other}/shares/{id}").status_code == 204

    assert len(shared.shares()) == 1


def test_what_makes_no_sense_is_refused(shared: Shared) -> None:
    yesterday = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    last = "9999-12-31T23:59:59-12:00"
    assert code(shared.share("nobody")) == (422, "invalid_email")
    assert code(shared.share(email_of(shared.owner))) == (422, "own_file")
    assert code(shared.share("a@example.com", expires_at=yesterday)) == (422, "end_date_passed")
    assert code(shared.share("a@example.com", expires_at=last)) == (422, "end_date_too_late")
    assert code(shared.share("a@example.com", "owner")) == (422, "invalid_request")
    assert shared.shares() == []


def test_many_invitations_are_refused_for_a_while(signed_in: SignedIn, database: Engine) -> None:
    shared = Shared(lambda: signed_in(invitations_per_hour=3), database)
    emails = [f"{number}@example.com" for number in range(8)]

    with ThreadPoolExecutor() as pool:
        answers = sorted(pool.map(lambda email: shared.share(email).status_code, emails))

    assert answers == [200] * 3 + [429] * 5
    # Taking one back does not allow another one, but those that are there can be changed.
    first = shared.shares()[0]
    assert shared.share(first["email"], "editor").status_code == 200
    shared.owner.delete(f"{shared.url}/shares/{first['id']}")
    assert code(shared.share("new@example.com")) == (429, "too_many_invitations")
    with Session(database) as db:
        db.execute(update(FileEvent).values(created_at=FileEvent.created_at - timedelta(hours=1)))
        db.commit()
    assert shared.share("new@example.com").status_code == 200


def test_endless_changes_are_refused_but_access_can_always_be_taken_away(shared: Shared) -> None:
    share = shared.share("a@example.com").json()
    with Session(shared.database) as db:
        first = db.scalars(select(FileEvent)).one()
        values = {"media_file_id": first.media_file_id, "actor_id": first.actor_id}
        for _ in range(199):
            event = FileEvent(**values, action="changed", email="a@example.com", role="viewer")
            db.add(event)
        db.commit()

    answer = shared.share("a@example.com", "editor")

    assert code(answer) == (429, "too_many_share_changes")
    assert shared.owner.delete(f"{shared.url}/shares/{share['id']}").status_code == 204
    assert shared.shares() == []


def test_the_history_tells_who_did_what(shared: Shared, signed_in: SignedIn) -> None:
    guest, until = signed_in(), (datetime.now(UTC) + timedelta(days=1)).isoformat()
    [owner_email, guest_email] = [email_of(shared.owner), email_of(guest)]
    transcript = f"{shared.url}/transcription"

    def write(browser: TestClient, word: str) -> None:
        version = browser.get(transcript).json()["segments"][0]["version"]
        paragraph = {"id": str(PARAGRAPH), "speaker": 1, "words": [{"text": word}]}
        body = {"changed": [{**paragraph, "version": version}], "removed": []}
        assert browser.put(f"{transcript}/segments", json=body).status_code == 200

    def history() -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = shared.owner.get(f"{shared.url}/history").json()["items"]
        return items[::-1]

    shared.owner.delete(f"{transcript}/edits")  # nothing to restore, so nothing to tell
    shared.share(guest_email, "editor", until)
    write(guest, "One.")
    write(guest, "Two.")
    write(guest, "Two.")  # changes nothing
    write(shared.owner, "Three.")
    names = {"names": {"1": "Asha"}, "version": 1}
    assert guest.put(f"{transcript}/speakers", json=names).status_code == 200
    shared.owner.delete(f"{transcript}/edits")
    write(guest, "Four.")  # within the same hour, but now the text is theirs again
    write(guest, "Five.")
    shared.owner.delete(f"{shared.url}/shares/{shared.shares()[0]['id']}")

    items = history()
    assert [(item["action"], item["by"]) for item in items] == [
        ("shared", owner_email),
        ("text_changed", guest_email),
        ("text_changed", owner_email),
        ("speakers_named", guest_email),
        ("restored", owner_email),
        ("text_changed", guest_email),
        ("removed", owner_email),
    ]
    assert (items[0]["email"], items[0]["role"]) == (guest_email, "editor")
    assert datetime.fromisoformat(items[0]["expires_at"]) == datetime.fromisoformat(until)
    assert (items[1]["email"], items[1]["role"], items[1]["expires_at"]) == (None, None, None)

    page = shared.owner.get(f"{shared.url}/history", params={"limit": 2, "offset": 1}).json()
    assert page == {"items": items[::-1][1:3], "total": 7}

    # Whoever goes on an hour later is listed again.
    with Session(shared.database) as db:
        db.execute(update(FileEvent).values(created_at=FileEvent.created_at - timedelta(hours=1)))
        db.commit()
    write(shared.owner, "Six.")
    assert [item["action"] for item in history()][7:] == ["text_changed"]


def test_correcting_text_does_not_use_up_the_limit_for_sharing(shared: Shared) -> None:
    with Session(shared.database) as db:
        owner_id = db.get_one(MediaFile, UUID(shared.id)).owner_id
        for _ in range(200):
            event = {"media_file_id": UUID(shared.id), "actor_id": owner_id}
            db.add(FileEvent(**event, action="text_changed"))
        db.commit()

    shared.share("a@example.com")

    assert shared.share("a@example.com", "editor").status_code == 200


def test_links_to_a_recording_work_for_ten_minutes(shared: Shared) -> None:
    links = shared.owner.get(f"{shared.url}/links").json()
    assert all("X-Amz-Expires=600&" in url for url in links.values())


def test_sharing_twice_at_once_makes_one_share(shared: Shared) -> None:
    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(lambda _: shared.share("a@example.com").json()["id"], range(6)))

    assert len(set(answers)) == 1
    assert shared.events() == [("shared", "viewer")]


def test_an_editor_is_remembered_and_a_deleted_file_is_gone_for_everybody(
    shared: Shared, signed_in: SignedIn
) -> None:
    guest = signed_in()
    shared.share(email_of(guest), "editor")
    assert guest.put(f"{shared.url}/transcription/segments", json=TEXT).status_code == 200
    text = shared.owner.get(f"{shared.url}/transcription").json()["segments"][0]["text"]
    assert text == "Bye."

    shared.owner.delete(shared.url)

    assert guest.get(shared.url).status_code == 404
    assert guest.get("/api/v1/files/shared").json()["total"] == 0
    with Session(shared.database) as db:
        db.query(MediaFile).delete()  # what the worker does last
        db.commit()
        assert db.scalars(select(func.count()).select_from(FileShare)).one() == 0


def test_sharing_needs_a_signed_in_user(
    shared: Shared, new_browser: Callable[..., TestClient]
) -> None:
    visitor = new_browser()
    for method, path in ROUTES:
        url = f"{shared.url}{path.format(share_id=SHARE)}"
        assert visitor.request(method, url).status_code == 401
    assert visitor.get("/api/v1/files/shared").status_code == 401
