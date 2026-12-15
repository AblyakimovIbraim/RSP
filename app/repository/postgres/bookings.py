"""Доступ к таблице bookings."""

from datetime import date

from app.domain.errors import ErrNotFound
from app.domain.models import Booking, NewBooking
from app.repository.postgres.base import PostgresRepository, pagination, required_row


class PostgresBookingRepository(PostgresRepository):
    async def create(self, data: NewBooking) -> Booking:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO bookings (property_id, guest_id, check_in, check_out, guest_count,
                     status, total_price, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                RETURNING id, property_id, guest_id, check_in, check_out,
                       guest_count, status, total_price, created_at
                """,
                (
                    data.property_id,
                    data.guest_id,
                    data.check_in,
                    data.check_out,
                    data.guest_count,
                    data.status,
                    data.total_price,
                ),
            )
            return Booking(**await required_row(cursor))

    async def get_by_id(self, record_id: int) -> Booking:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT id, property_id, guest_id, check_in, check_out,
                       guest_count, status, total_price, created_at
                FROM bookings WHERE id = %s
                """,
                (record_id,),
            )
            return Booking(**await required_row(cursor))

    async def list(self, limit: int, offset: int) -> list[Booking]:
        page = pagination(limit, offset)
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT id, property_id, guest_id, check_in, check_out,
                       guest_count, status, total_price, created_at
                FROM bookings ORDER BY id LIMIT %s OFFSET %s
                """,
                page,
            )
            return [Booking(**row) for row in await cursor.fetchall()]

    async def delete(self, record_id: int) -> None:
        await self.delete_record("DELETE FROM bookings WHERE id = %s", record_id)

    async def update_status(self, record_id: int, status: str) -> Booking:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                UPDATE bookings SET status = %s WHERE id = %s
                RETURNING id, property_id, guest_id, check_in, check_out,
                          guest_count, status, total_price, created_at
                """,
                (status, record_id),
            )
            if cursor.rowcount == 0:
                raise ErrNotFound("Бронирование не найдено")
            return Booking(**await required_row(cursor))

    async def has_overlap(self, property_id: int, start: date, end: date) -> bool:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM bookings
                    WHERE property_id = %s AND status IN ('pending', 'confirmed')
                      AND check_in < %s AND check_out > %s
                ) AS overlaps
                """,
                (property_id, end, start),
            )
            return (await required_row(cursor))["overlaps"]

    async def has_block_overlap(self, property_id: int, start: date, end: date) -> bool:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM availability_blocks
                    WHERE property_id = %s AND start_date < %s AND end_date > %s
                ) AS overlaps
                """,
                (property_id, end, start),
            )
            return (await required_row(cursor))["overlaps"]
