"""Rules for getting and using transcription minutes."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.minutes import repository
from app.modules.minutes.models import MinutesEntry, Reason
from app.modules.minutes.repository import HistoryItem
from app.modules.minutes.rounding import minutes_for

Package = Literal[30, 60, 120]
PRICES: dict[Package, int] = {30: 149, 60: 249, 120: 449}  # rupees, made up for the demo
Card = Literal["accepted", "declined"]


class NotEnoughMinutes(AppError):
    status, code = 402, "not_enough_minutes"

    def __init__(self, needed: int, balance: int) -> None:
        self.message = f"This recording needs {_count(needed)}, and you have {balance}."


class SiteLimitReached(AppError):
    status, code = 429, "site_limit_reached"
    message = "We can't transcribe any more today. Please try again tomorrow."


class TestPaymentsOff(AppError):
    status, code = 403, "test_payments_off"
    message = "More minutes are not available yet."


class TestLimitReached(AppError):
    status, code = 429, "test_limit_reached"

    def __init__(self, left: int) -> None:
        self.message = (
            f"You can add only {_count(left)} more today."
            if left > 0
            else "You have added all test minutes for today. Please try again tomorrow."
        )


class CardDeclined(AppError):
    status, code = 402, "card_declined"
    message = "Your card was declined. Nothing was paid. Please try another card."


class PaymentMismatch(AppError):
    status, code = 409, "payment_mismatch"
    message = "This payment was already used for something else."


@dataclass(frozen=True)
class PricedPackage:
    minutes: Package
    price: int


@dataclass(frozen=True)
class TestPayment:
    packages: list[PricedPackage]
    left_today: int


@dataclass(frozen=True)
class Minutes:
    balance: int
    # None while test payments are switched off.
    test_payment: TestPayment | None


def read(db: Session, settings: Settings, user_id: UUID) -> Minutes:
    _give_free_minutes(db, settings, user_id)
    minutes = _current(db, settings, user_id)
    db.commit()
    return minutes


def list_history(
    db: Session, settings: Settings, user_id: UUID, limit: int, offset: int
) -> tuple[list[HistoryItem], int]:
    _give_free_minutes(db, settings, user_id)
    history = repository.list_entries(db, user_id, limit, offset)
    db.commit()
    return history


def charge(
    db: Session,
    settings: Settings,
    user_id: UUID,
    *,
    transcription_id: UUID,
    file_id: UUID,
    seconds: float,
) -> None:
    """Take the minutes for one attempt. The caller commits, together with starting it."""
    needed = minutes_for(seconds)
    repository.wait_for_turn(db, user_id)
    _give_free_minutes(db, settings, user_id)
    balance = repository.balance(db, user_id)
    if balance < needed:
        raise NotEnoughMinutes(needed, balance)
    repository.wait_for_site_turn(db)
    used = repository.used_by_everyone(db, _start_of_day())
    if used + needed > settings.daily_transcription_minutes:
        raise SiteLimitReached
    entry = MinutesEntry(
        user_id=user_id,
        minutes=-needed,
        reason=Reason.TRANSCRIPTION,
        transcription_id=transcription_id,
        media_file_id=file_id,
    )
    repository.add(db, entry)


def give_back(db: Session, transcription_id: UUID) -> None:
    """Return what a transcription without a result has cost. Safe to repeat. The caller commits."""
    charged = repository.find_charge(db, transcription_id)
    if charged is None:  # started before minutes existed
        return
    repository.wait_for_turn(db, charged.user_id)
    minutes = repository.still_charged(db, transcription_id)
    if minutes <= 0:
        return
    entry = MinutesEntry(
        user_id=charged.user_id,
        minutes=minutes,
        reason=Reason.RETURNED,
        transcription_id=transcription_id,
        media_file_id=charged.media_file_id,
    )
    repository.add(db, entry)


def add_test_minutes(
    db: Session,
    settings: Settings,
    user_id: UUID,
    payment_id: UUID,
    minutes: Package,
    card: Card,
) -> Minutes:
    """Pretend that the user has paid. Repeating it with the same ID adds nothing."""
    if not settings.test_payments:
        raise TestPaymentsOff
    repository.wait_for_turn(db, user_id)
    earlier = repository.find(db, payment_id)
    if earlier is None:
        added = repository.added_by_test_payments(db, user_id, _start_of_day())
        if added + minutes > settings.daily_test_minutes:
            raise TestLimitReached(settings.daily_test_minutes - added)
        if card == "declined":
            raise CardDeclined
        entry = MinutesEntry(
            id=payment_id, user_id=user_id, minutes=minutes, reason=Reason.TEST_PAYMENT
        )
        repository.add(db, entry)
    elif (earlier.user_id, earlier.minutes, earlier.reason) != (
        user_id,
        minutes,
        Reason.TEST_PAYMENT,
    ):
        raise PaymentMismatch
    return read(db, settings, user_id)


def _give_free_minutes(db: Session, settings: Settings, user_id: UUID) -> None:
    """On first use and not at sign-up, so that accounts from before have them too."""
    if settings.free_trial_minutes and not repository.has_free_minutes(db, user_id):
        repository.add_free_minutes(db, user_id, settings.free_trial_minutes, datetime.now(UTC))


def _current(db: Session, settings: Settings, user_id: UUID) -> Minutes:
    test_payment = None
    if settings.test_payments:
        added = repository.added_by_test_payments(db, user_id, _start_of_day())
        packages = [PricedPackage(minutes, price) for minutes, price in PRICES.items()]
        test_payment = TestPayment(packages, max(0, settings.daily_test_minutes - added))
    return Minutes(repository.balance(db, user_id), test_payment)


def _start_of_day() -> datetime:
    return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def _count(minutes: int) -> str:
    return "1 minute" if minutes == 1 else f"{minutes} minutes"
