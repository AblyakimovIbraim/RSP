"""Контракты HTTP-запросов и ответов ЛР №7."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

DbId = Annotated[int, Field(gt=0, le=2**63 - 1)]
GuestCount = Annotated[int, Field(gt=0, le=2**31 - 1)]
NonEmptyText = Annotated[str, Field(min_length=1)]


class InputDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PropertyWrite(InputDTO):
    property_type_id: DbId
    title: NonEmptyText
    city: NonEmptyText
    address: NonEmptyText
    max_guests: GuestCount
    base_nightly_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    weekend_markup_percent: Decimal = Field(ge=0, max_digits=5, decimal_places=2)
    is_active: bool


class PropertyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    host_id: int
    property_type_id: int
    title: str
    city: str
    address: str
    max_guests: int
    base_nightly_price: float
    weekend_markup_percent: float
    is_active: bool


class BookingCreate(InputDTO):
    property_id: DbId
    check_in: date
    check_out: date
    guest_count: GuestCount


class BookingPatch(InputDTO):
    status: Literal["confirmed", "rejected", "cancelled"]


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    guest_id: int
    property_id: int
    check_in: date
    check_out: date
    guest_count: int
    status: str
    total_price: float
    created_at: datetime


class ErrorResponse(BaseModel):
    code: str
    message: str
    timestamp: datetime
