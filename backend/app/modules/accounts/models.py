"""Users, their sign-in sessions, codes sent by email, and recent sign-in attempts."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, LargeBinary, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    # Stored trimmed and in lower case, so the unique constraint covers every spelling.
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    # Each user's files are numbered 1, 2, 3 and so on. Numbers are never used again.
    last_file_number: Mapped[int] = mapped_column(default=0, server_default="0")


class SignInSession(TimestampMixin, Base):
    __tablename__ = "sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Only a hash: someone who can read the database cannot use the sessions in it.
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class SignInAttempt(TimestampMixin, Base):
    """Kept for unknown emails too, so being blocked does not reveal that an account exists."""

    __tablename__ = "sign_in_attempts"
    __table_args__ = (
        Index("ix_sign_in_attempts_email_created_at", "email", "created_at"),  # counting
        Index("ix_sign_in_attempts_created_at", "created_at"),  # forgetting old ones
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(Text)


class EmailVerification(TimestampMixin, Base):
    """A code sent by email. Its ID is known only to the browser that asked for it, so nobody can
    be tricked into confirming someone else's request."""

    __tablename__ = "email_verifications"
    __table_args__ = (
        Index("ix_email_verifications_email_created_at", "email", "created_at"),  # counting
        Index("ix_email_verifications_created_at", "created_at"),  # forgetting old ones
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Text)
    purpose: Mapped[str] = mapped_column(Text)
    code_hash: Mapped[bytes] = mapped_column(LargeBinary)
    # The password chosen at sign-up, kept here until the email is proven. Null for resets.
    password_hash: Mapped[str | None] = mapped_column(Text)
    guesses: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
