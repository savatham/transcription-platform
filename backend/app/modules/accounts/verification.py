"""Proves that people own their email address: they must type in a code we send there.

Used to create an account and to replace a forgotten password. No account exists until its email
is proven, so every row in `users` has a working address.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.integrations.email import Email
from app.modules.accounts import repository
from app.modules.accounts.models import User
from app.modules.accounts.passwords import hash_password
from app.modules.accounts.service import (
    FORGET_CODES_AFTER,
    TooManyAttempts,
    check_new_password,
    parse_email,
    start_session,
)

MAXIMUM_GUESSES = 5

# No letters or digits that look alike.
_LETTERS_AND_DIGITS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class Purpose(StrEnum):
    SIGN_UP = "sign_up"
    RESET_PASSWORD = "reset_password"  # noqa: S105


class EmailTaken(AppError):
    status, code = 409, "email_taken"
    message = "An account with this email already exists. Sign in instead."


class WrongCode(AppError):
    status, code = 422, "wrong_code"
    message = "That code is not correct. Check the newest email from us."


class CodeExpired(AppError):
    status, code = 410, "code_expired"
    message = "This code no longer works. Ask for a new one."


@dataclass(frozen=True)
class SentCode:
    verification_id: UUID
    # None when there is no account to reset. The caller must not let the visitor notice.
    email: Email | None
    # Whether the visitor may be told that sending failed; for resets it would reveal accounts.
    failure_may_be_shown: bool


def request_sign_up(db: Session, settings: Settings, email: str, password: str) -> SentCode:
    email = parse_email(email)
    check_new_password(password)
    if repository.find_user_by_email(db, email):
        raise EmailTaken
    db.commit()  # releases the database connection during the slow hashing
    return _create_code(db, settings, email, Purpose.SIGN_UP, hash_password(password))


def confirm_sign_up(
    db: Session, settings: Settings, verification_id: UUID, code: str
) -> tuple[User, str]:
    """Create the account and return it with a new session token."""
    pending = _check_code(db, verification_id, Purpose.SIGN_UP, code)
    now = datetime.now(UTC)
    repository.wait_for_turn(db, pending.email)
    if pending.password_hash is None or not repository.use_verification(db, verification_id, now):
        raise CodeExpired
    try:
        user = repository.add_user(db, pending.email, pending.password_hash)
    except IntegrityError as error:  # confirmed in another browser meanwhile
        db.rollback()
        raise EmailTaken from error
    repository.expire_all_verifications(db, user.email, Purpose.SIGN_UP, now)
    token = start_session(db, settings, user)
    db.commit()
    return user, token


def request_password_reset(db: Session, settings: Settings, email: str) -> SentCode:
    """Behaves the same whether or not the account exists."""
    return _create_code(db, settings, parse_email(email), Purpose.RESET_PASSWORD, None)


def confirm_password_reset(
    db: Session, settings: Settings, verification_id: UUID, code: str, password: str
) -> tuple[User, str]:
    """Replace the password, sign out everywhere, and return a new session token."""
    check_new_password(password)
    pending = _check_code(db, verification_id, Purpose.RESET_PASSWORD, code)
    password_hash = hash_password(password)

    now = datetime.now(UTC)
    repository.wait_for_turn(db, pending.email)
    user = repository.lock_user(db, pending.email)
    if user is None or not repository.use_verification(db, verification_id, now):
        raise CodeExpired
    user.password_hash = password_hash
    # Someone else who could read the mailbox may still hold another code.
    repository.expire_all_verifications(db, user.email, Purpose.RESET_PASSWORD, now)
    repository.delete_all_sessions(db, user.id)
    repository.forget_attempts(db, user.email)
    token = start_session(db, settings, user)
    db.commit()
    return user, token


def resend_code(db: Session, settings: Settings, verification_id: UUID) -> SentCode:
    """Send a new code for the same request. The old code stops working."""
    old = repository.find_verification(db, verification_id)
    if old is None:
        raise CodeExpired
    purpose, email, password_hash = Purpose(old.purpose), old.email, old.password_hash
    sent = _create_code(db, settings, email, purpose, password_hash)
    repository.expire_verification(db, verification_id, datetime.now(UTC))
    db.commit()
    return sent


def _create_code(
    db: Session, settings: Settings, email: str, purpose: Purpose, password_hash: str | None
) -> SentCode:
    now = datetime.now(UTC)
    verification_id = uuid4()
    code = _new_code(purpose)
    lifetime = timedelta(minutes=settings.email_code_lifetime_minutes)
    if not repository.add_verification(
        db,
        id=verification_id,
        email=email,
        purpose=purpose,
        password_hash=password_hash,
        code_hash=_hash_code(verification_id, code),
        expires_at=now + lifetime,
        limit=settings.email_codes_per_hour,
        count_since=now - FORGET_CODES_AFTER,
    ):
        raise TooManyAttempts
    is_reset = purpose == Purpose.RESET_PASSWORD
    exists = repository.find_user_by_email(db, email) is not None
    db.commit()
    return SentCode(
        verification_id,
        email=_write_email(email, purpose, code, settings) if exists or not is_reset else None,
        failure_may_be_shown=not is_reset,
    )


def _check_code(
    db: Session, verification_id: UUID, purpose: Purpose, code: str
) -> repository.PendingVerification:
    # Counted before comparing, so parallel guesses cannot slip through.
    pending = repository.count_guess(
        db, verification_id, purpose, MAXIMUM_GUESSES, datetime.now(UTC)
    )
    db.commit()
    if pending is None:
        raise CodeExpired
    if not hmac.compare_digest(pending.code_hash, _hash_code(verification_id, code)):
        raise WrongCode
    return pending


def _new_code(purpose: Purpose) -> str:
    if purpose == Purpose.SIGN_UP:
        return f"{secrets.randbelow(10**6):06}"
    # Longer, because guessing it would open an existing account with its recordings.
    return "".join(secrets.choice(_LETTERS_AND_DIGITS) for _ in range(8))


def _hash_code(verification_id: UUID, code: str) -> bytes:
    typed = "".join(code.split()).replace("-", "").upper()
    return hashlib.sha256(f"{verification_id}:{typed}".encode()).digest()


def _write_email(to: str, purpose: Purpose, code: str, settings: Settings) -> Email:
    if purpose == Purpose.SIGN_UP:
        subject, reason = "Confirm your email address", "finish creating your account"
    else:
        subject, reason = "Reset your password", "choose a new password"
    return Email(
        to=to,
        subject=subject,
        text=(
            f"Your code is: {code}\n\n"
            f"Enter it on the page you have open to {reason}. "
            f"It works for {settings.email_code_lifetime_minutes} minutes.\n\n"
            "Never share this code. If you did not ask for it, you can ignore this email.\n"
        ),
    )
