from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.config import Settings, get_settings
from app.modules.accounts.dependencies import CurrentUser, DbSession
from app.modules.minutes import service
from app.modules.minutes.schemas import (
    HistoryItemResponse,
    MinutesHistory,
    MinutesResponse,
    TestPaymentRequest,
)
from app.modules.minutes.service import Minutes

router = APIRouter(prefix="/minutes", tags=["minutes"])

AppSettings = Annotated[Settings, Depends(get_settings)]


@router.get("", response_model=MinutesResponse, summary="How many minutes the user has left")
def get_minutes(user: CurrentUser, db: DbSession, settings: AppSettings) -> Minutes:
    return service.read(db, settings, user.id)


@router.get("/history", response_model=MinutesHistory, summary="Minutes added and used")
def list_history(
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> MinutesHistory:
    items, total = service.list_history(db, settings, user.id, limit, offset)
    return MinutesHistory(
        items=[HistoryItemResponse.model_validate(item) for item in items], total=total
    )


@router.post(
    "/test-payments",
    response_model=MinutesResponse,
    summary="Add minutes without real money, for trying the app. Safe to repeat",
)
def add_test_minutes(
    body: TestPaymentRequest, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Minutes:
    return service.add_test_minutes(db, settings, user.id, body.id, body.minutes, body.card)
