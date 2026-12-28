import json
import re
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore
from types import ModuleType
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Engine, event, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.integrations.email import Email, EmailNotSent, get_email_sender
from app.main import create_app
from app.modules.accounts import passwords, router, service, verification
from app.modules.accounts.models import EmailVerification, SignInAttempt, SignInSession, User

EMAIL, PASSWORD = "jane@example.com", "correct horse battery"
CREDENTIALS = {"email": EMAIL, "password": PASSWORD}
WRONG = {"email": EMAIL, "password": "not the password"}

NewBrowser = Callable[..., TestClient]


@pytest.fixture
def inbox() -> list[Email]:
    return []


def sign_up(browser: TestClient, inbox: list[Email], body: dict[str, str] = CREDENTIALS) -> None:
    """Create an account the way a person does, with the code from the email."""
    asked = browser.post("/api/v1/auth/sign-up", json=body)
    assert asked.status_code == 202
    created = confirm(browser, asked.json()["verification_id"], code_in(inbox[-1]))
    assert created.status_code == 201


def confirm(browser: TestClient, verification_id: str, code: str) -> Response:
    body = {"verification_id": verification_id, "code": code}
    return browser.post("/api/v1/auth/sign-up/confirm", json=body)


def reset(browser: TestClient, verification_id: str, code: str, password: str) -> Response:
    body = {"verification_id": verification_id, "code": code, "password": password}
    return browser.post("/api/v1/auth/password-reset/confirm", json=body)


def code_in(email: Email) -> str:
    found = re.search(r"Your code is: (\S+)", email.text)
    assert found
    return found[1]


@pytest.fixture
def new_browser(database: Engine, inbox: list[Email]) -> NewBrowser:
    """Each call returns a client with its own cookies, all sharing one database."""

    def open_browser(**settings: object) -> TestClient:
        def session() -> Iterator[Session]:
            with Session(database) as db:
                yield db

        app = create_app()
        app.dependency_overrides[get_session] = session
        app.dependency_overrides[get_email_sender] = lambda: inbox.append
        app.dependency_overrides[get_settings] = lambda: Settings().model_copy(update=settings)
        return TestClient(app)

    return open_browser


def code(response: Response) -> object:
    return response.json()["error"]["code"]


def test_sign_up_sign_out_and_sign_in_again(new_browser: NewBrowser, inbox: list[Email]) -> None:
    browser = new_browser()

    sign_up(browser, inbox, {"email": " Jane@Example.com ", "password": PASSWORD})
    assert inbox[0].to == EMAIL
    assert browser.get("/api/v1/auth/me").json()["email"] == EMAIL

    old_session = browser.cookies["session"]
    assert browser.post("/api/v1/auth/sign-out").status_code == 204
    assert "session" not in browser.cookies

    copied = new_browser()
    copied.cookies.set("session", old_session)
    assert copied.get("/api/v1/auth/me").status_code == 401

    assert browser.post("/api/v1/auth/sign-in", json=CREDENTIALS).status_code == 200
    assert browser.get("/api/v1/auth/me").status_code == 200


def test_there_is_no_account_until_the_email_is_proven(
    new_browser: NewBrowser, database: Engine
) -> None:
    browser = new_browser()
    asked = browser.post("/api/v1/auth/sign-up", json=CREDENTIALS)

    wrong = confirm(browser, asked.json()["verification_id"], "not it")

    assert (wrong.status_code, code(wrong)) == (422, "wrong_code")
    assert "session" not in browser.cookies
    assert browser.post("/api/v1/auth/sign-in", json=CREDENTIALS).status_code == 401
    with Session(database) as db:
        assert db.scalars(select(User)).all() == []


def test_signing_up_twice_changes_nothing(new_browser: NewBrowser, inbox: list[Email]) -> None:
    sign_up(new_browser(), inbox)
    other = new_browser()

    again = other.post("/api/v1/auth/sign-up", json={**WRONG, "email": "JANE@example.com"})

    assert (again.status_code, code(again)) == (409, "email_taken")
    assert len(inbox) == 1
    assert other.post("/api/v1/auth/sign-in", json=CREDENTIALS).status_code == 200


def test_a_code_works_only_in_the_browser_that_asked_for_it(
    new_browser: NewBrowser, inbox: list[Email]
) -> None:
    """Otherwise a stranger could sign up with your email and their password, and hope that you
    type in the code."""
    stranger, owner = new_browser(), new_browser()
    stranger.post("/api/v1/auth/sign-up", json=WRONG)
    asked = owner.post("/api/v1/auth/sign-up", json=CREDENTIALS).json()["verification_id"]

    assert code(confirm(owner, asked, code_in(inbox[0]))) == "wrong_code"
    assert confirm(owner, asked, code_in(inbox[1])).status_code == 201
    assert new_browser().post("/api/v1/auth/sign-in", json=WRONG).status_code == 401


def test_a_code_creates_one_account_even_when_sent_twice_at_once(
    new_browser: NewBrowser, inbox: list[Email]
) -> None:
    browsers = [new_browser() for _ in range(4)]
    asked = browsers[0].post("/api/v1/auth/sign-up", json=CREDENTIALS).json()["verification_id"]

    with ThreadPoolExecutor() as pool:
        answers = pool.map(lambda b: confirm(b, asked, code_in(inbox[0])), browsers)

    assert sorted(answer.status_code for answer in answers) == [201, 410, 410, 410]


def test_codes_cannot_be_guessed(new_browser: NewBrowser, inbox: list[Email]) -> None:
    browsers = [new_browser() for _ in range(8)]
    asked = browsers[0].post("/api/v1/auth/sign-up", json=CREDENTIALS).json()["verification_id"]

    with ThreadPoolExecutor() as pool:
        answers = pool.map(lambda b: confirm(b, asked, "000 000 0"), browsers)

    assert sorted(answer.status_code for answer in answers) == [410] * 3 + [422] * 5
    assert code(confirm(browsers[0], asked, code_in(inbox[0]))) == "code_expired"


def test_an_old_code_no_longer_works(
    new_browser: NewBrowser, inbox: list[Email], database: Engine
) -> None:
    browser = new_browser()
    asked = browser.post("/api/v1/auth/sign-up", json=CREDENTIALS).json()["verification_id"]
    with Session(database) as db:
        db.execute(update(EmailVerification).values(expires_at=datetime.now(UTC)))
        db.commit()

    assert code(confirm(browser, asked, code_in(inbox[0]))) == "code_expired"


def test_a_new_code_replaces_the_old_one(new_browser: NewBrowser, inbox: list[Email]) -> None:
    browser = new_browser()
    first = browser.post("/api/v1/auth/sign-up", json=CREDENTIALS).json()["verification_id"]

    second = browser.post("/api/v1/auth/resend-code", json={"verification_id": first})

    assert second.status_code == 202
    assert code(confirm(browser, first, code_in(inbox[0]))) == "code_expired"
    assert confirm(browser, second.json()["verification_id"], code_in(inbox[1])).is_success


def test_nobody_can_flood_an_inbox(new_browser: NewBrowser, inbox: list[Email]) -> None:
    browser = new_browser(email_codes_per_hour=3)
    asked = browser.post("/api/v1/auth/sign-up", json=CREDENTIALS).json()["verification_id"]
    for _ in range(4):
        again = browser.post("/api/v1/auth/resend-code", json={"verification_id": asked})
    also = browser.post("/api/v1/auth/password-reset", json={"email": EMAIL})

    assert (again.status_code, also.status_code) == (429, 429)
    assert len(inbox) == 3


def test_codes_asked_for_at_the_same_time_are_all_counted(
    new_browser: NewBrowser, inbox: list[Email]
) -> None:
    sign_up(new_browser(), inbox)
    browsers = [new_browser(email_codes_per_hour=4) for _ in range(8)]

    with ThreadPoolExecutor() as pool:
        answers = pool.map(
            lambda b: b.post("/api/v1/auth/password-reset", json={"email": EMAIL}), browsers
        )

    assert sorted(answer.status_code for answer in answers) == [202] * 4 + [429] * 4
    assert len(inbox) == 1 + 4  # the first is from signing up


def test_a_reset_ends_every_other_reset_code(new_browser: NewBrowser, inbox: list[Email]) -> None:
    """Otherwise someone who had read the mailbox could take the account back."""
    stranger, owner = new_browser(), new_browser()
    sign_up(owner, inbox)
    ids = [
        browser.post("/api/v1/auth/password-reset", json={"email": EMAIL}).json()["verification_id"]
        for browser in (stranger, owner)
    ]

    assert reset(owner, ids[1], code_in(inbox[2]), "the owner chose this").status_code == 200

    assert code(reset(stranger, ids[0], code_in(inbox[1]), "a stranger chose this")) == (
        "code_expired"
    )
    assert owner.get("/api/v1/auth/me").status_code == 200


@pytest.mark.parametrize("racing", ["sign-in", "reset"])
def test_a_reset_wins_over_a_request_that_is_still_hashing(
    new_browser: NewBrowser, inbox: list[Email], monkeypatch: pytest.MonkeyPatch, racing: str
) -> None:
    stranger, owner = new_browser(), new_browser()
    sign_up(owner, inbox)
    ids = [
        browser.post("/api/v1/auth/password-reset", json={"email": EMAIL}).json()["verification_id"]
        for browser in (stranger, owner)
    ]
    module, name = (
        (service, "verify_password") if racing == "sign-in" else (verification, "hash_password")
    )
    original = getattr(module, name)

    def reset_meanwhile(*arguments: str) -> object:
        monkeypatch.setattr(module, name, original)
        result = original(*arguments)
        assert reset(owner, ids[1], code_in(inbox[2]), "the owner chose this").status_code == 200
        return result

    monkeypatch.setattr(module, name, reset_meanwhile)
    if racing == "sign-in":
        answer = stranger.post("/api/v1/auth/sign-in", json=CREDENTIALS)
        assert (answer.status_code, code(answer)) == (401, "invalid_credentials")
    else:
        answer = reset(stranger, ids[0], code_in(inbox[1]), "a stranger chose this")
        assert (answer.status_code, code(answer)) == (410, "code_expired")

    assert stranger.get("/api/v1/auth/me").status_code == 401
    assert owner.get("/api/v1/auth/me").status_code == 200


def test_addresses_and_passwords_of_unfinished_sign_ups_are_forgotten(
    new_browser: NewBrowser, inbox: list[Email], database: Engine
) -> None:
    abandoned, browser = new_browser(), new_browser()
    abandoned.post("/api/v1/auth/sign-up", json=WRONG)
    sign_up(browser, inbox)
    with Session(database) as db:
        assert db.scalars(select(EmailVerification.password_hash)).all() == [None]
        db.execute(
            update(EmailVerification).values(created_at=datetime.now(UTC) - timedelta(hours=2))
        )
        db.commit()

    browser.post("/api/v1/auth/sign-in", json=CREDENTIALS)

    with Session(database) as db:
        assert db.scalars(select(EmailVerification)).all() == []


def test_a_forgotten_password_can_be_replaced(new_browser: NewBrowser, inbox: list[Email]) -> None:
    elsewhere, browser = new_browser(), new_browser(sign_in_attempt_limit=1)
    sign_up(elsewhere, inbox)
    browser.post("/api/v1/auth/sign-in", json=WRONG)  # now blocked
    asked = browser.post("/api/v1/auth/password-reset", json={"email": EMAIL})
    verification_id, new_password = asked.json()["verification_id"], "a completely new one"

    assert code(reset(browser, verification_id, code_in(inbox[1]), "short")) == "weak_password"
    typed = code_in(inbox[1]).lower()
    typed = f" {typed[:4]}-{typed[4:]} "
    assert reset(browser, verification_id, typed, new_password).status_code == 200

    assert browser.get("/api/v1/auth/me").status_code == 200
    assert elsewhere.get("/api/v1/auth/me").status_code == 401
    assert code(reset(browser, verification_id, typed, new_password)) == "code_expired"
    new = {"email": EMAIL, "password": new_password}
    assert browser.post("/api/v1/auth/sign-in", json=new).status_code == 200
    assert new_browser().post("/api/v1/auth/sign-in", json=CREDENTIALS).status_code == 401


def test_a_reset_does_not_reveal_whether_an_account_exists(
    new_browser: NewBrowser, inbox: list[Email]
) -> None:
    def fail(email: Email) -> None:
        inbox.append(email)
        raise EmailNotSent

    sign_up(new_browser(), inbox)
    browser = new_browser()
    # Even when sending fails, which can only happen for an account that exists.
    app = browser.app
    app.dependency_overrides[get_email_sender] = lambda: fail  # type: ignore[attr-defined]
    answers = [
        browser.post("/api/v1/auth/password-reset", json={"email": email})
        for email in (EMAIL, "nobody@example.com")
    ]

    assert [answer.status_code for answer in answers] == [202, 202]
    assert [answer.json().keys() for answer in answers] == [{"verification_id"}] * 2
    assert [email.to for email in inbox] == [EMAIL, EMAIL]
    guesses = [reset(browser, a.json()["verification_id"], "x", PASSWORD) for a in answers]
    assert [code(guess) for guess in guesses] == ["wrong_code", "wrong_code"]


def test_a_reset_email_is_sent_after_the_answer(inbox: list[Email]) -> None:
    """The time it takes would show that the account exists."""
    background = BackgroundTasks()
    sent = verification.SentCode(uuid4(), Email(EMAIL, "Hello", "Hi"), failure_may_be_shown=False)

    router._deliver(sent, inbox.append, background)

    assert inbox == []
    assert len(background.tasks) == 1


def test_a_sign_up_code_cannot_reset_a_password(
    new_browser: NewBrowser, inbox: list[Email], database: Engine
) -> None:
    browser = new_browser()
    asked = browser.post("/api/v1/auth/sign-up", json=CREDENTIALS).json()["verification_id"]
    sign_up(new_browser(), inbox)
    with Session(database) as db:  # signing up ended the first code; only its purpose is tested
        later = datetime.now(UTC) + timedelta(minutes=5)
        db.execute(update(EmailVerification).values(expires_at=later))
        db.commit()

    assert code(reset(browser, asked, code_in(inbox[0]), PASSWORD)) == "code_expired"


def test_sign_up_says_when_the_email_could_not_be_sent(new_browser: NewBrowser) -> None:
    def fail(email: Email) -> None:
        raise EmailNotSent

    browser = new_browser()
    browser.app.dependency_overrides[get_email_sender] = lambda: fail  # type: ignore[attr-defined]

    answer = browser.post("/api/v1/auth/sign-up", json=CREDENTIALS)

    assert (answer.status_code, code(answer)) == (503, "email_not_sent")


def test_wrong_email_and_wrong_password_look_the_same(
    new_browser: NewBrowser, inbox: list[Email]
) -> None:
    browser = new_browser()
    sign_up(browser, inbox)
    browser.cookies.clear()

    answers = [
        browser.post("/api/v1/auth/sign-in", json=body)
        for body in (WRONG, {**CREDENTIALS, "email": "nobody@example.com"})
    ]

    errors = [answer.json()["error"] for answer in answers]
    assert [answer.status_code for answer in answers] == [401, 401]
    assert errors[0]["code"] == errors[1]["code"] == "invalid_credentials"
    assert errors[0]["message"] == errors[1]["message"]
    assert "session" not in browser.cookies


def test_repeated_guesses_are_blocked_for_a_while(
    new_browser: NewBrowser, database: Engine, inbox: list[Email]
) -> None:
    sign_up(new_browser(), inbox)
    browser = new_browser(sign_in_attempt_limit=3)

    def sign_in(body: dict[str, str]) -> int:
        return browser.post("/api/v1/auth/sign-in", json=body).status_code

    assert [sign_in(WRONG) for _ in range(4)] == [401, 401, 401, 429]
    assert sign_in(CREDENTIALS) == 429

    unknown = {**WRONG, "email": "nobody@example.com"}
    assert [sign_in(unknown) for _ in range(4)] == [401, 401, 401, 429]

    with Session(database) as db:
        db.execute(update(SignInAttempt).values(created_at=datetime.now(UTC) - timedelta(hours=1)))
        db.commit()
    assert sign_in(CREDENTIALS) == 200
    assert [sign_in(WRONG) for _ in range(3)] == [401, 401, 401]


def test_an_expired_session_no_longer_works(
    new_browser: NewBrowser, database: Engine, inbox: list[Email]
) -> None:
    browser = new_browser()
    sign_up(browser, inbox)

    with Session(database) as db:
        db.execute(update(SignInSession).values(expires_at=datetime.now(UTC)))
        db.commit()

    answer = browser.get("/api/v1/auth/me")
    assert (answer.status_code, code(answer)) == (401, "not_signed_in")


@pytest.mark.parametrize(
    ("email", "password", "expected"),
    [
        ("not-an-email", PASSWORD, "invalid_email"),
        ("jane@example.com,x", PASSWORD, "invalid_email"),
        ("jane\x00@example.com", PASSWORD, "invalid_email"),
        ("=?utf-8?q?jane?=@example.com", PASSWORD, "invalid_email"),
        ("=?utf-8?q?=6aane?=@example.com", PASSWORD, "invalid_email"),
        ("=?utf-8?q?jane=0d=0a?=@example.com", PASSWORD, "invalid_email"),
        (EMAIL, "elevenchars", "weak_password"),
        (EMAIL, "x" * 129, "invalid_request"),
        (EMAIL, "\ud800" + PASSWORD, "invalid_request"),
        ("\ud800" + EMAIL, PASSWORD, "invalid_request"),
    ],
)
def test_bad_sign_up_details_are_refused(
    new_browser: NewBrowser, email: str, password: str, expected: str
) -> None:
    # Built by hand: the test client itself refuses to send half characters.
    body = json.dumps({"email": email, "password": password})
    answer = new_browser().post(
        "/api/v1/auth/sign-up", content=body, headers={"Content-Type": "application/json"}
    )

    assert (answer.status_code, code(answer)) == (422, expected)


def test_secrets_are_stored_hashed_and_never_logged(
    new_browser: NewBrowser,
    database: Engine,
    capsys: pytest.CaptureFixture[str],
    inbox: list[Email],
) -> None:
    browser = new_browser()
    sign_up(browser, inbox)
    browser.post("/api/v1/auth/sign-in", json=WRONG)

    with Session(database) as db:
        user = db.scalars(select(User)).one()
        session = db.scalars(select(SignInSession)).one()
    logs = capsys.readouterr().out
    assert user.password_hash.startswith("scrypt$")
    assert PASSWORD not in user.password_hash
    assert browser.cookies["session"].encode() not in session.token_hash
    assert "Request finished" in logs
    for secret in (
        PASSWORD,
        WRONG["password"],
        EMAIL,
        code_in(inbox[0]),
        browser.cookies["session"],
    ):
        assert secret not in logs


@pytest.mark.parametrize(("environment", "secure"), [("local", False), ("production", True)])
def test_the_cookie_is_hidden_from_scripts_and_secure_when_deployed(
    new_browser: NewBrowser, environment: str, secure: bool, inbox: list[Email]
) -> None:
    sign_up(new_browser(), inbox)
    answer = new_browser(environment=environment).post("/api/v1/auth/sign-in", json=CREDENTIALS)

    cookie = answer.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert ("Secure" in cookie) is secure


def test_guesses_sent_at_the_same_time_are_all_counted(new_browser: NewBrowser) -> None:
    browsers = [new_browser(sign_in_attempt_limit=3) for _ in range(8)]

    with ThreadPoolExecutor() as pool:
        answers = pool.map(lambda b: b.post("/api/v1/auth/sign-in", json=WRONG), browsers)

    assert sorted(answer.status_code for answer in answers) == [401] * 3 + [429] * 5


def test_trying_again_while_blocked_does_not_extend_the_block(
    new_browser: NewBrowser, database: Engine
) -> None:
    browser = new_browser(sign_in_attempt_limit=2)
    for _ in range(5):
        browser.post("/api/v1/auth/sign-in", json=WRONG)

    with Session(database) as db:
        assert len(db.scalars(select(SignInAttempt)).all()) == 2


def test_signing_in_again_ends_the_previous_session(
    new_browser: NewBrowser, inbox: list[Email]
) -> None:
    browser = new_browser()
    sign_up(browser, inbox)
    copied = new_browser()
    copied.cookies.set("session", browser.cookies["session"])

    browser.post("/api/v1/auth/sign-in", json=CREDENTIALS)

    assert copied.get("/api/v1/auth/me").status_code == 401
    assert browser.get("/api/v1/auth/me").status_code == 200


def test_hashing_always_happens_and_never_holds_a_database_connection(
    new_browser: NewBrowser, database: Engine, monkeypatch: pytest.MonkeyPatch, inbox: list[Email]
) -> None:
    """An unknown email must take as long as a known one, and slow hashing must not use up the
    connections that every other request needs."""
    in_use = 0
    seen: list[int] = []

    def count(change: int) -> Callable[..., None]:
        def on_event(*_: object) -> None:
            nonlocal in_use
            in_use += change

        return on_event

    event.listen(database, "checkout", count(1))
    event.listen(database, "checkin", count(-1))

    def watched(module: ModuleType, name: str) -> None:
        original = getattr(module, name)

        def wrapper(*arguments: str) -> object:
            seen.append(in_use)
            return original(*arguments)

        monkeypatch.setattr(module, name, wrapper)

    watched(verification, "hash_password")
    watched(service, "verify_password")
    browser = new_browser()

    sign_up(browser, inbox)
    browser.post("/api/v1/auth/sign-in", json=CREDENTIALS)
    browser.post("/api/v1/auth/sign-in", json={**WRONG, "email": "nobody@example.com"})

    assert seen == [0, 0, 0]


def test_a_busy_server_says_so_instead_of_queueing(
    new_browser: NewBrowser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(passwords, "_slots", BoundedSemaphore(0))
    monkeypatch.setattr(passwords, "_MAX_WAIT_SECONDS", 0.01)

    answer = new_browser().post("/api/v1/auth/sign-in", json=CREDENTIALS)

    assert (answer.status_code, code(answer)) == (503, "server_busy")
