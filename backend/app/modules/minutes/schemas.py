from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.minutes.service import Card, Package


class PackageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    minutes: Package
    price: Annotated[int, Field(description="In Indian rupees")]


class TestPaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    packages: Annotated[list[PackageResponse], Field(description="What can be bought at once")]
    left_today: Annotated[int, Field(description="Minutes that can still be added today (UTC)")]


class MinutesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    balance: int
    test_payment: Annotated[
        TestPaymentResponse | None, Field(description="Null if test payments are switched off")
    ]


class TestPaymentRequest(BaseModel):
    id: Annotated[UUID, Field(description="Chosen by the client. The same one is added only once")]
    minutes: Package
    card: Annotated[Card, Field(description="Which sample card to pretend to pay with")]


class HistoryItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    minutes: Annotated[int, Field(description="Below zero when they were used")]
    reason: Literal["free", "test_payment", "transcription", "returned"]
    file_id: Annotated[UUID | None, Field(description="Null if there is none any more")]
    file_title: str | None


class MinutesHistory(BaseModel):
    items: list[HistoryItemResponse]
    total: int
