"""Rules for signing in and signing out. Creating an account is in verification.py."""

import hashlib
import re
import secrets
from collections.abc import Collection
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.accounts import repository
from app.modules.accounts.models import User
from app.modules.accounts.passwords import UNKNOWN_USER_HASH, verify_password

MINIMUM_PASSWORD_LENGTH = 12

# Codes sent by email are forgotten after this long.
FORGET_CODES_AFTER = timedelta(hours=1)

# Whether an address really works is proven by sending a code to it. "=" and "?" are refused
# because email headers can spell one address in endless ways with them ("=?utf-8?q?jane?=@..."),
# and each spelling would get its own limit.
_WORD = r"[a-z0-9!#$%&'*+/^_`{|}~-]+"
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_EMAIL = re.compile(rf"{_WORD}(?:\.{_WORD})*@{_LABEL}(?:\.{_LABEL})+")


class InvalidEmail(AppError):
    status, code, message = 422, "invalid_email", "Enter a valid email address."


class WeakPassword(AppError):
    status, code = 422, "weak_password"
    message = f"Use a password of at least {MINIMUM_PASSWORD_LENGTH} characters."


class InvalidCredentials(AppError):
    status, code, message = 401, "invalid_credentials", "The email or password is not correct."


class TooManyAttempts(AppError):
    status, code = 429, "too_many_attempts"
    message = "Too many attempts. Please wait a while and try again."


def sign_in(
    db: Session, settings: Settings, email: str, password: str, old_token: str | None
) -> tuple[User, str]:
    """Return the account and a new session token, or raise the same error for any mismatch.

    The new session replaces the one in `old_token`, if any.
    """
    email = _normalise(email)
    if not _EMAIL.fullmatch(email):
        raise InvalidCredentials

    # Counted before checking the password, so parallel guesses cannot slip through.
    window = timedelta(minutes=settings.sign_in_attempt_window_minutes)
    if not repository.record_attempt(
        db, email, settings.sign_in_attempt_limit, datetime.now(UTC) - window
    ):
        raise TooManyAttempts
    db.commit()

    user = repository.find_user_by_email(db, email)
    password_hash = user.password_hash if user else UNKNOWN_USER_HASH
    db.commit()  # releases the database connection during the slow hashing
    if not verify_password(password, password_hash) or user is None:
        raise InvalidCredentials
    # The password may have been replaced during the hashing. Without this check, someone with the
    # old one could stay signed in.
    user = repository.lock_user(db, email)
    if user is None or user.password_hash != password_hash:
        raise InvalidCredentials

    now = datetime.now(UTC)
    repository.forget_attempts(db, email)
    repository.delete_expired_sessions(db, now)
    repository.delete_old_verifications(db, now - FORGET_CODES_AFTER)
    if old_token:
        repository.delete_session(db, _hash_token(old_token))
    token = start_session(db, settings, user)
    db.commit()
    return user, token


def sign_out(db: Session, token: str) -> None:
    repository.delete_session(db, _hash_token(token))
    db.commit()


def find_signed_in_user(db: Session, token: str) -> User | None:
    return repository.find_user_by_session(db, _hash_token(token), datetime.now(UTC))


def next_file_number(db: Session, user_id: UUID) -> int:
    """The caller commits. Until then, other files of this user wait for their number."""
    return repository.next_file_number(db, user_id)


def find_user_id(db: Session, email: str) -> UUID | None:
    """For other modules. `email` is as `parse_email` returns it."""
    user = repository.find_user_by_email(db, email)
    return user.id if user else None


def find_emails(db: Session, user_ids: Collection[UUID]) -> dict[UUID, str]:
    return repository.find_emails(db, user_ids)


def _normalise(email: str) -> str:
    return email.strip().lower()


def parse_email(email: str) -> str:
    """Return the address as we store it, or raise InvalidEmail."""
    email = _normalise(email)
    if not _EMAIL.fullmatch(email):
        raise InvalidEmail
    return email


def check_new_password(password: str) -> None:
    if len(password) < MINIMUM_PASSWORD_LENGTH:
        raise WeakPassword


def start_session(db: Session, settings: Settings, user: User) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(days=settings.session_lifetime_days)
    repository.add_session(db, user.id, _hash_token(token), expires_at)
    return token


def _hash_token(token: str) -> bytes:
    # A fast hash is enough: the token is long and random, unlike a password.
    return hashlib.sha256(token.encode()).digest()
