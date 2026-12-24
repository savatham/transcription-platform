from contextlib import suppress
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Response, status

from app.core.config import Settings, get_settings
from app.integrations.email import Email, EmailNotSent, EmailSender, get_email_sender
from app.modules.accounts import service, verification
from app.modules.accounts.dependencies import (
    SESSION_COOKIE,
    CurrentUser,
    DbSession,
    SessionToken,
)
from app.modules.accounts.models import User
from app.modules.accounts.schemas import (
    Credentials,
    PasswordResetConfirmation,
    PasswordResetRequest,
    ResendRequest,
    SignUpConfirmation,
    UserResponse,
    VerificationResponse,
)
from app.modules.accounts.verification import SentCode

router = APIRouter(prefix="/auth", tags=["accounts"])

AppSettings = Annotated[Settings, Depends(get_settings)]
Sender = Annotated[EmailSender, Depends(get_email_sender)]


def _set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_lifetime_days * 24 * 60 * 60,
        httponly=True,
        # Local development has no HTTPS.
        secure=settings.environment != "local",
        samesite="lax",
    )


def _deliver(sent: SentCode, send: EmailSender, background: BackgroundTasks) -> None:
    if sent.email is None:
        return
    if sent.failure_may_be_shown:
        send(sent.email)
    else:
        # After the response: the time it takes would show that the account exists.
        background.add_task(_send_quietly, send, sent.email)


def _send_quietly(send: EmailSender, email: Email) -> None:
    with suppress(EmailNotSent):  # already logged; the visitor can ask for a new code
        send(email)


@router.post(
    "/sign-up",
    response_model=VerificationResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ask for an account; sends a code to the email address",
)
def sign_up(
    body: Credentials,
    db: DbSession,
    settings: AppSettings,
    send: Sender,
    background: BackgroundTasks,
) -> SentCode:
    password = body.password.get_secret_value()
    sent = verification.request_sign_up(db, settings, body.email, password)
    _deliver(sent, send, background)
    return sent


@router.post(
    "/sign-up/confirm",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create the account with the code from the email, and sign in",
)
def confirm_sign_up(
    body: SignUpConfirmation, response: Response, db: DbSession, settings: AppSettings
) -> User:
    user, token = verification.confirm_sign_up(db, settings, body.verification_id, body.code)
    _set_session_cookie(response, settings, token)
    return user


@router.post(
    "/password-reset",
    response_model=VerificationResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Forgotten password; sends a code if the account exists",
)
def request_password_reset(
    body: PasswordResetRequest,
    db: DbSession,
    settings: AppSettings,
    send: Sender,
    background: BackgroundTasks,
) -> SentCode:
    sent = verification.request_password_reset(db, settings, body.email)
    _deliver(sent, send, background)
    return sent


@router.post(
    "/password-reset/confirm",
    response_model=UserResponse,
    summary="Set a new password with the code from the email, and sign in",
)
def confirm_password_reset(
    body: PasswordResetConfirmation, response: Response, db: DbSession, settings: AppSettings
) -> User:
    user, token = verification.confirm_password_reset(
        db, settings, body.verification_id, body.code, body.password.get_secret_value()
    )
    _set_session_cookie(response, settings, token)
    return user


@router.post(
    "/resend-code",
    response_model=VerificationResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a new code; the old one stops working",
)
def resend_code(
    body: ResendRequest,
    db: DbSession,
    settings: AppSettings,
    send: Sender,
    background: BackgroundTasks,
) -> SentCode:
    sent = verification.resend_code(db, settings, body.verification_id)
    _deliver(sent, send, background)
    return sent


@router.post("/sign-in", response_model=UserResponse, summary="Sign in")
def sign_in(
    body: Credentials,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    old_token: SessionToken,
) -> User:
    user, token = service.sign_in(
        db, settings, body.email, body.password.get_secret_value(), old_token
    )
    _set_session_cookie(response, settings, token)
    return user


@router.post("/sign-out", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out")
def sign_out(response: Response, db: DbSession, token: SessionToken) -> None:
    """Also succeeds when nobody is signed in."""
    if token:
        service.sign_out(db, token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me", response_model=UserResponse, summary="Who is signed in")
def me(user: CurrentUser) -> User:
    return user
