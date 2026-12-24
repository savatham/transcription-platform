"""`CurrentUser` protects a route: it answers 401 unless the caller is signed in."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import APIKeyCookie
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_session
from app.modules.accounts import service
from app.modules.accounts.models import User

SESSION_COOKIE = "session"

DbSession = Annotated[Session, Depends(get_session)]
SessionToken = Annotated[str | None, Depends(APIKeyCookie(name=SESSION_COOKIE, auto_error=False))]


class NotSignedIn(AppError):
    status, code, message = 401, "not_signed_in", "Please sign in."


def get_current_user(db: DbSession, token: SessionToken) -> User:
    user = service.find_signed_in_user(db, token) if token else None
    if user is None:
        raise NotSignedIn
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
