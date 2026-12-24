"""Sends plain-text emails over SMTP: to the local test inbox, or to a real email service."""

import logging
import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from functools import partial
from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.errors import AppError

TIMEOUT_SECONDS = 5

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str


EmailSender = Callable[[Email], None]


class EmailNotSent(AppError):
    status, code = 503, "email_not_sent"
    message = "We could not send the email. Check the address, or try again in a moment."


def send_with_smtp(settings: Settings, email: Email) -> None:
    """Raise EmailNotSent if the email service does not accept the message."""
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = email.to
    message["Subject"] = email.subject
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid()
    message.set_content(email.text)

    tls = ssl.create_default_context()
    host, port = settings.smtp_host, settings.smtp_port
    try:
        with (
            smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_SECONDS, context=tls)
            if settings.smtp_security == "tls"
            else smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS)
        ) as client:
            if settings.smtp_security == "starttls":
                client.starttls(context=tls)
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            # The recipient is given separately, so it is never reinterpreted from the header.
            client.send_message(message, to_addrs=[email.to])
    except (OSError, smtplib.SMTPException) as error:
        # Not the error's own message: it can quote the address.
        reply = getattr(error, "smtp_code", None)
        logger.error("Email not sent: %s, server reply code %s", type(error).__name__, reply)
        raise EmailNotSent from None


def get_email_sender(settings: Annotated[Settings, Depends(get_settings)]) -> EmailSender:
    return partial(send_with_smtp, settings)
