"""Модели записей и входные данные для их создания."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class DomainRecord(BaseModel):
    model_config = ConfigDict(frozen=True)


class NewUser(DomainRecord):
    email: str
    password_hash: str = Field(exclude=True, repr=False)
    display_name: str
    role: str


class User(NewUser):
    id: int


class NewProperty(DomainRecord):
    host_id: int
    property_type_id: int
    title: str
    city: str
    address: str
    max_guests: int
    base_nightly_price: Decimal
    weekend_markup_percent: Decimal
    is_active: bool


class Property(NewProperty):
    id: int


class PropertyType(DomainRecord):
    id: int
    name: str


class BookingDraft(DomainRecord):
    property_id: int
    guest_id: int
    check_in: date
    check_out: date
    guest_count: int


class NewBooking(BookingDraft):
    status: str
    total_price: Decimal


class Booking(NewBooking):
    id: int
    created_at: datetime
