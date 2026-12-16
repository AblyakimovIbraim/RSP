"""Модульные проверки сервисов с заглушками хранилища."""

import asyncio
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.domain.errors import ErrInvalidInput
from app.domain.models import Booking, BookingDraft, Property, User
from app.service.bookings import BookingService, calculate_total
from app.service.properties import PropertyService


class CatalogStub:
    def __init__(self):
        self.property = Property(
            id=5, host_id=1, property_type_id=1, title="Учебный объект", city="Москва",
            address="Учебный адрес", max_guests=2, base_nightly_price=Decimal("3000.03"),
            weekend_markup_percent=Decimal("50"), is_active=True,
        )
        self.locked = None

    async def lock(self, property_id):
        self.locked = property_id

    async def get_by_id(self, property_id):
        assert self.locked == property_id
        return self.property

    async def special_prices(self, property_id, start, end):
        assert self.locked == property_id
        return {date(2030, 5, 11): Decimal("4200")}

    async def list_active(self, limit, offset):
        assert (limit, offset) == (2, 4)
        return [self.property]


class BookingStub:
    async def has_overlap(self, *interval):
        return False

    async def has_block_overlap(self, *interval):
        return False

    async def create(self, data):
        return Booking(id=8, created_at=datetime(2030, 5, 1, tzinfo=timezone.utc), **data.model_dump())


class UsersStub:
    async def get_by_id(self, identifier):
        return User(id=identifier, email="guest@example.invalid", password_hash="synthetic",
                    display_name="Гость", role="guest")


@pytest.fixture
def booking_case():
    catalog = CatalogStub()

    @asynccontextmanager
    async def transaction():
        yield SimpleNamespace(properties=catalog, bookings=BookingStub(), users=UsersStub())

    service = BookingService(transaction, today=lambda: date(2030, 5, 8))
    draft = BookingDraft(property_id=5, guest_id=2, check_in=date(2030, 5, 10),
                         check_out=date(2030, 5, 13), guest_count=2)
    return service, draft


def test_server_price_uses_override_and_rounds_weekend_night(booking_case):
    service, draft = booking_case
    result = asyncio.run(service.create(draft))
    assert result.status == "pending" and result.total_price == Decimal("11700.08")


def test_booking_rejects_past_date_using_injected_clock(booking_case):
    service, draft = booking_case
    with pytest.raises(ErrInvalidInput, match="прошедшие даты"):
        asyncio.run(service.create(draft.model_copy(update={"check_in": date(2030, 5, 7)})))


def test_booking_rejects_over_capacity(booking_case):
    service, draft = booking_case
    with pytest.raises(ErrInvalidInput, match="вместимость"):
        asyncio.run(service.create(draft.model_copy(update={"guest_count": 3})))


def test_property_service_passes_page_to_repository():
    catalog = CatalogStub()
    service = PropertyService(catalog, None)
    assert asyncio.run(service.list(2, 4)) == [catalog.property]


def test_booking_rejects_equal_dates_before_accessing_repository():
    def transaction():
        raise AssertionError("Хранилище не должно использоваться для пустого интервала")

    service = BookingService(transaction)
    draft = BookingDraft(property_id=5, guest_id=2, check_in=date(2030, 5, 10),
                         check_out=date(2030, 5, 10), guest_count=1)
    with pytest.raises(ErrInvalidInput, match="предшествовать"):
        asyncio.run(service.create(draft))


def test_weekly_price_counts_two_weekend_nights_and_excludes_checkout():
    prop = CatalogStub().property.model_copy(update={
        "base_nightly_price": Decimal("1000"), "weekend_markup_percent": Decimal("50"),
    })
    draft = BookingDraft(property_id=5, guest_id=2, check_in=date(2030, 5, 11),
                         check_out=date(2030, 5, 18), guest_count=1)
    assert calculate_total(draft, prop, {date(2030, 5, 12): Decimal("1300")}) == Decimal("7800")
