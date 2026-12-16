"""Контракты HTTP-запросов и ответов ЛР №7."""

from datetime import date, datetime
from decimal import Decimal
from math import isfinite
import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, SecretStr, ValidationInfo,
    WithJsonSchema, field_validator,
)
from pydantic_core import PydanticCustomError

DbId = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
GuestCount = Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]


def json_number(value: object) -> object:
    if type(value) not in (int, float) or isinstance(value, float) and not isfinite(value):
        raise PydanticCustomError("json_value_type", "must be a JSON number")
    return value


def json_string(value: object) -> str:
    if not isinstance(value, str):
        raise PydanticCustomError("json_value_type", "must be a JSON string")
    return value


def calendar_date(value: object) -> str:
    text = json_string(value)
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text) is None:
        raise PydanticCustomError("date_format", "must use YYYY-MM-DD")
    return text


CalendarDate = Annotated[date, BeforeValidator(calendar_date)]
Money = Annotated[
    Decimal, BeforeValidator(json_number), Field(gt=0, max_digits=12, decimal_places=2),
    WithJsonSchema({"type": "number", "minimum": 0.01, "maximum": 9999999999.99, "multipleOf": 0.01}),
]
Markup = Annotated[
    Decimal, BeforeValidator(json_number), Field(ge=0, max_digits=5, decimal_places=2),
    WithJsonSchema({"type": "number", "minimum": 0, "maximum": 999.99, "multipleOf": 0.01}),
]


class InputDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[EmailStr, Field(max_length=254), BeforeValidator(json_string)]
    password: Annotated[SecretStr, Field(min_length=8, max_length=128), BeforeValidator(json_string)]
    display_name: Annotated[str, Field(strict=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$")]
    role: Annotated[Literal["guest", "host"], BeforeValidator(json_string)]

    @field_validator("display_name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> str:
        return json_string(value).strip()


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[str, Field(strict=True, max_length=254)]
    password: Annotated[SecretStr, Field(max_length=128), BeforeValidator(json_string)]


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    role: Literal["guest", "host"]


class TokenResponse(BaseModel):
    accessToken: str


class PropertyTypeCreate(InputDTO):
    name: Annotated[str, Field(strict=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$")]


class PropertyTypeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class PropertyWrite(InputDTO):
    property_type_id: DbId
    title: Annotated[str, Field(strict=True, min_length=1, max_length=200, pattern=r"^[^\x00]+$")]
    city: Annotated[str, Field(strict=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$")]
    address: Annotated[str, Field(strict=True, min_length=1, max_length=300, pattern=r"^[^\x00]+$")]
    max_guests: GuestCount
    base_nightly_price: Money
    weekend_markup_percent: Markup
    is_active: Annotated[bool, Field(strict=True)]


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
    check_in: CalendarDate
    check_out: CalendarDate
    guest_count: GuestCount

    @field_validator("check_out")
    @classmethod
    def check_interval(cls, check_out: date, info: ValidationInfo) -> date:
        check_in = info.data.get("check_in")
        if check_in is not None and check_out <= check_in:
            raise PydanticCustomError("date_order", "must be later than check_in")
        return check_out


class BookingPatch(InputDTO):
    status: Annotated[Literal["confirmed", "rejected", "cancelled"], BeforeValidator(json_string)]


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


class ErrorDetail(BaseModel):
    field: str
    issue: str


class Error(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] | None = None
    requestId: UUID
    timestamp: datetime


class ErrorResponse(BaseModel):
    error: Error
