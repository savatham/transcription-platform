import smtplib
import ssl
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.core.config import Settings
from app.integrations.email import Email, EmailNotSent, send_with_smtp

EMAIL = Email(to="jane@example.com", subject="Hello", text="Your code is: 123456")


def settings(**changes: Any) -> Settings:
    """Every email setting is given, so a developer's own .env can never send real email here."""
    local = {"smtp_host": "test", "smtp_security": "none", "smtp_username": "", "smtp_password": ""}
    return Settings(**{**local, **changes})


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    connect = MagicMock()
    monkeypatch.setattr(smtplib, "SMTP", connect)
    monkeypatch.setattr(smtplib, "SMTP_SSL", connect)
    client: MagicMock = connect.return_value.__enter__.return_value
    return client


def test_the_connection_is_encrypted_before_the_password_is_sent(server: MagicMock) -> None:
    send_with_smtp(settings(smtp_security="starttls", smtp_username="me"), EMAIL)

    assert [call[0] for call in server.method_calls] == ["starttls", "login", "send_message"]
    context = server.starttls.call_args.kwargs["context"]
    assert context.check_hostname
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert server.send_message.call_args.kwargs["to_addrs"] == [EMAIL.to]


def test_a_refused_email_is_reported_without_logging_the_address(
    server: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    server.send_message.side_effect = smtplib.SMTPRecipientsRefused({EMAIL.to: (550, b"unknown")})

    with pytest.raises(EmailNotSent):
        send_with_smtp(settings(), EMAIL)

    assert "SMTPRecipientsRefused" in caplog.text
    assert EMAIL.to not in caplog.text
