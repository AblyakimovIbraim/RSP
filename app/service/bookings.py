"""Расчёт цены и транзакционные операции с бронированием."""

from collections.abc import Callable, Mapping
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from app.domain.errors import ErrConflict, ErrForbidden, ErrInvalidInput
from app.domain.models import Booking, BookingDraft, NewBooking, Property, User
from app.repository.interfaces import Transaction

KOPECK = Decimal("0.01")
MAX_PRICE = Decimal("9999999999.99")


def moscow_today() -> date:
    return datetime.now(ZoneInfo("Europe/Moscow")).date()


def calculate_total(data: BookingDraft, prop: Property, prices: Mapping[date, Decimal]) -> Decimal:
    base = prop.base_nightly_price
    weekend = (base * (1 + prop.weekend_markup_percent / 100)).quantize(KOPECK, ROUND_HALF_UP)
    nights = (data.check_out - data.check_in).days
    weeks, tail = divmod(nights, 7)
    weekend_nights = 2 * weeks + sum(
        (data.check_in.weekday() + delta) % 7 >= 5 for delta in range(tail)
    )
    total = base * (nights - weekend_nights) + weekend * weekend_nights
    for night, price in prices.items():
        total += price - (weekend if night.weekday() >= 5 else base)
    if not 0 < total <= MAX_PRICE:
        raise ErrInvalidInput("Стоимость выходит за допустимые пределы")
    return total


class BookingService:
    def __init__(self, transaction: Transaction, today: Callable[[], date] = moscow_today) -> None:
        self.transaction = transaction
        self.today = today

    async def create(self, data: BookingDraft) -> Booking:
        if data.check_in >= data.check_out:
            raise ErrInvalidInput("Дата заезда должна предшествовать дате выезда")
        if isinstance(data, NewBooking) and data.status != "pending":
            raise ErrInvalidInput("Новое бронирование должно иметь статус pending")

        async with self.transaction() as repos:
            await repos.properties.lock(data.property_id)
            prop = await repos.properties.get_by_id(data.property_id)
            if data.check_in < self.today():
                raise ErrInvalidInput("Нельзя забронировать жильё на прошедшие даты")
            if not 1 <= data.guest_count <= prop.max_guests:
                raise ErrInvalidInput("Число гостей превышает вместимость или меньше единицы")
            if not prop.is_active:
                raise ErrConflict("Объект недоступен для бронирования")
            if (await repos.users.get_by_id(data.guest_id)).role != "guest":
                raise ErrForbidden("Бронирование может создать только гость")
            interval = (data.property_id, data.check_in, data.check_out)
            if await repos.bookings.has_overlap(*interval):
                raise ErrConflict("Период пересекается с активным бронированием")
            if await repos.bookings.has_block_overlap(*interval):
                raise ErrConflict("Период пересекается с блокировкой")
            prices = await repos.properties.special_prices(*interval)
            return await repos.bookings.create(NewBooking(
                property_id=data.property_id, guest_id=data.guest_id,
                check_in=data.check_in, check_out=data.check_out, guest_count=data.guest_count,
                status="pending", total_price=calculate_total(data, prop, prices),
            ))

    async def get(self, booking_id: int, actor: User) -> Booking:
        async with self.transaction() as repos:
            booking = await repos.bookings.get_by_id(booking_id)
            prop = await repos.properties.get_by_id(booking.property_id)
            self.check_access(booking, prop, actor)
            return booking

    async def change_status(self, booking_id: int, status: str, actor: User) -> Booking:
        async with self.transaction() as repos:
            booking = await repos.bookings.get_by_id(booking_id)
            await repos.properties.lock(booking.property_id)
            booking = await repos.bookings.get_by_id(booking_id)
            prop = await repos.properties.get_by_id(booking.property_id)
            self.check_access(booking, prop, actor)
            if status == "cancelled":
                if actor.role not in {"guest", "admin"}:
                    raise ErrForbidden("Отменить бронирование может гость или администратор")
                allowed = booking.status in {"pending", "confirmed"} and self.today() < booking.check_in
            else:
                if actor.role not in {"host", "admin"}:
                    raise ErrForbidden("Обработать заявку может хозяин или администратор")
                allowed = booking.status == "pending" and (
                    status == "rejected" or (status == "confirmed" and self.today() < booking.check_out)
                )
            if not allowed:
                raise ErrConflict("Недопустимый переход статуса")
            return await repos.bookings.update_status(booking_id, status)

    @staticmethod
    def check_access(booking: Booking, prop: Property, actor: User) -> None:
        if (actor.role == "admin" or actor.role == "guest" and actor.id == booking.guest_id
                or actor.role == "host" and actor.id == prop.host_id):
            return
        raise ErrForbidden("Нет доступа к бронированию")
