"""Транзакционная операция сохранения бронирования."""

from app.domain.errors import ErrConflict, ErrInvalidInput
from app.domain.models import Booking, NewBooking
from app.repository.interfaces import Transaction


class BookingService:
    def __init__(self, transaction: Transaction) -> None:
        self.transaction = transaction

    async def create(self, data: NewBooking) -> Booking:
        if data.check_in >= data.check_out:
            raise ErrInvalidInput("Дата заезда должна предшествовать дате выезда")
        if data.status != "pending":
            raise ErrInvalidInput("Новое бронирование должно иметь статус pending")

        async with self.transaction() as repositories:
            await repositories.properties.lock(data.property_id)
            interval = (data.property_id, data.check_in, data.check_out)
            if await repositories.bookings.has_overlap(*interval):
                raise ErrConflict("Период пересекается с активным бронированием")
            if await repositories.bookings.has_block_overlap(*interval):
                raise ErrConflict("Период пересекается с блокировкой")
            return await repositories.bookings.create(data)
