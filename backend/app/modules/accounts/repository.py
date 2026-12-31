"""All database access for accounts. The caller commits."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.modules.accounts.models import EmailVerification, SignInAttempt, SignInSession, User


def find_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def find_emails(db: Session, user_ids: Collection[UUID]) -> dict[UUID, str]:
    rows = db.execute(select(User.id, User.email).where(User.id.in_(user_ids)))
    return {row.id: row.email for row in rows}


def lock_user(db: Session, email: str) -> User | None:
    """Read the account afresh and keep others from changing it until the caller commits."""
    query = select(User).where(User.email == email).with_for_update()
    return db.scalar(query, execution_options={"populate_existing": True})


def add_user(db: Session, email: str, password_hash: str) -> User:
    """Raise IntegrityError if the email is already registered."""
    user = User(email=email, password_hash=password_hash)
    db.add(user)
    db.flush()
    return user


def next_file_number(db: Session, user_id: UUID) -> int:
    counted = (
        update(User)
        .where(User.id == user_id)
        .values(last_file_number=User.last_file_number + 1)
        .returning(User.last_file_number)
        .execution_options(synchronize_session=False)
    )
    return db.scalars(counted).one()


def add_session(db: Session, user_id: UUID, token_hash: bytes, expires_at: datetime) -> None:
    db.add(SignInSession(user_id=user_id, token_hash=token_hash, expires_at=expires_at))


def find_user_by_session(db: Session, token_hash: bytes, now: datetime) -> User | None:
    return db.scalar(
        select(User)
        .join(SignInSession, SignInSession.user_id == User.id)
        .where(SignInSession.token_hash == token_hash, SignInSession.expires_at > now)
    )


def delete_session(db: Session, token_hash: bytes) -> None:
    db.execute(delete(SignInSession).where(SignInSession.token_hash == token_hash))


def delete_all_sessions(db: Session, user_id: UUID) -> None:
    db.execute(delete(SignInSession).where(SignInSession.user_id == user_id))


def delete_expired_sessions(db: Session, now: datetime) -> None:
    # SKIP LOCKED here and below: two clean-ups at once must not wait for each other.
    old = select(SignInSession.id).where(SignInSession.expires_at <= now)
    db.execute(
        delete(SignInSession).where(SignInSession.id.in_(old.with_for_update(skip_locked=True)))
    )


def wait_for_turn(db: Session, email: str) -> None:
    """Until the caller commits, others using the same email wait here, so none is miscounted."""
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(email, 0))))


def record_attempt(db: Session, email: str, limit: int, forget_before: datetime) -> bool:
    """Record a sign-in attempt, or return False if the limit is already reached.

    Refused attempts are not recorded, so trying again does not make the block last longer.
    """
    wait_for_turn(db, email)
    old = select(SignInAttempt.id).where(SignInAttempt.created_at < forget_before)
    db.execute(
        delete(SignInAttempt).where(SignInAttempt.id.in_(old.with_for_update(skip_locked=True)))
    )
    recent = (
        select(func.count())
        .select_from(SignInAttempt)
        .where(SignInAttempt.email == email, SignInAttempt.created_at >= forget_before)
    )
    if db.scalars(recent).one() >= limit:
        return False
    db.add(SignInAttempt(email=email))
    return True


def forget_attempts(db: Session, email: str) -> None:
    db.execute(delete(SignInAttempt).where(SignInAttempt.email == email))


@dataclass(frozen=True)
class PendingVerification:
    email: str
    code_hash: bytes
    password_hash: str | None


def delete_old_verifications(db: Session, before: datetime) -> None:
    old = select(EmailVerification.id).where(EmailVerification.created_at < before)
    db.execute(
        delete(EmailVerification).where(
            EmailVerification.id.in_(old.with_for_update(skip_locked=True))
        )
    )


def add_verification(
    db: Session,
    *,
    id: UUID,
    email: str,
    purpose: str,
    password_hash: str | None,
    code_hash: bytes,
    expires_at: datetime,
    limit: int,
    count_since: datetime,
) -> bool:
    """Store a new code, or return False if this email was sent too many since `count_since`.

    Also forgets everything older than that.
    """
    wait_for_turn(db, email)
    delete_old_verifications(db, count_since)
    recent = (
        select(func.count())
        .select_from(EmailVerification)
        .where(EmailVerification.email == email, EmailVerification.created_at >= count_since)
    )
    if db.scalars(recent).one() >= limit:
        return False
    db.add(
        EmailVerification(
            id=id,
            email=email,
            purpose=purpose,
            password_hash=password_hash,
            code_hash=code_hash,
            expires_at=expires_at,
        )
    )
    return True


def find_verification(db: Session, id: UUID) -> EmailVerification | None:
    return db.get(EmailVerification, id)


def count_guess(
    db: Session, id: UUID, purpose: str, limit: int, now: datetime
) -> PendingVerification | None:
    """Use up one guess. Return None if there are none left or the code has expired."""
    row = db.execute(
        update(EmailVerification)
        .where(
            EmailVerification.id == id,
            EmailVerification.purpose == purpose,
            EmailVerification.guesses < limit,
            EmailVerification.expires_at > now,
        )
        .values(guesses=EmailVerification.guesses + 1)
        .returning(
            EmailVerification.email, EmailVerification.code_hash, EmailVerification.password_hash
        )
    ).one_or_none()
    return PendingVerification(*row) if row else None


def use_verification(db: Session, id: UUID, now: datetime) -> bool:
    """Remove the code. Return False if it was used or stopped working in the meantime."""
    deleted = delete(EmailVerification).where(
        EmailVerification.id == id, EmailVerification.expires_at > now
    )
    return db.scalar(deleted.returning(EmailVerification.id)) is not None


def expire_verification(db: Session, id: UUID, now: datetime) -> None:
    """Stop a code from working, but keep counting it as sent."""
    db.execute(update(EmailVerification).where(EmailVerification.id == id).values(expires_at=now))


def expire_all_verifications(db: Session, email: str, purpose: str, now: datetime) -> None:
    """Stop every such code from working and drop its password, but keep counting it as sent."""
    db.execute(
        update(EmailVerification)
        .where(EmailVerification.email == email, EmailVerification.purpose == purpose)
        .values(expires_at=now, password_hash=None)
    )
