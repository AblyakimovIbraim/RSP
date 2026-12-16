"""Доступ к таблице properties."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.domain.models import Property, NewProperty, PropertyType
from app.domain.errors import ErrNotFound
from app.repository.postgres.base import PostgresRepository, pagination, required_row


class PostgresPropertyRepository(PostgresRepository):
    async def create(self, data: NewProperty) -> Property:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO properties (host_id, property_type_id, title, city, address,
                     max_guests, base_nightly_price, weekend_markup_percent, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, host_id, property_type_id, title, city,
                       address, max_guests, base_nightly_price, weekend_markup_percent, is_active
                """,
                (
                    data.host_id,
                    data.property_type_id,
                    data.title,
                    data.city,
                    data.address,
                    data.max_guests,
                    data.base_nightly_price,
                    data.weekend_markup_percent,
                    data.is_active,
                ),
            )
            return Property(**await required_row(cursor))

    async def get_by_id(self, record_id: int) -> Property:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT id, host_id, property_type_id, title, city,
                       address, max_guests, base_nightly_price, weekend_markup_percent, is_active
                FROM properties WHERE id = %s
                """,
                (record_id,),
            )
            return Property(**await required_row(cursor))

    async def list(self, limit: int, offset: int) -> list[Property]:
        page = pagination(limit, offset)
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT id, host_id, property_type_id, title, city,
                       address, max_guests, base_nightly_price, weekend_markup_percent, is_active
                FROM properties ORDER BY id LIMIT %s OFFSET %s
                """,
                page,
            )
            return [Property(**row) for row in await cursor.fetchall()]

    async def delete(self, record_id: int) -> None:
        await self.delete_record("DELETE FROM properties WHERE id = %s", record_id)

    async def update(self, record_id: int, data: NewProperty) -> Property:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                UPDATE properties
                SET host_id = %s, property_type_id = %s, title = %s, city = %s,
                    address = %s, max_guests = %s, base_nightly_price = %s,
                    weekend_markup_percent = %s, is_active = %s
                WHERE id = %s
                RETURNING id, host_id, property_type_id, title, city,
                       address, max_guests, base_nightly_price, weekend_markup_percent, is_active
                """,
                (
                    data.host_id, data.property_type_id, data.title, data.city,
                    data.address, data.max_guests, data.base_nightly_price,
                    data.weekend_markup_percent, data.is_active, record_id,
                ),
            )
            if cursor.rowcount == 0:
                raise ErrNotFound("Объект не найден")
            return Property(**await required_row(cursor))

    async def lock(self, property_id: int) -> None:
        async with self.cursor() as cursor:
            await cursor.execute(
                "SELECT id FROM properties WHERE id = %s FOR UPDATE", (property_id,),
            )
            await required_row(cursor)

    async def list_active(self, limit: int, offset: int) -> list[Property]:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT id, host_id, property_type_id, title, city, address,
                       max_guests, base_nightly_price, weekend_markup_percent, is_active
                FROM properties WHERE is_active ORDER BY id LIMIT %s OFFSET %s
                """,
                pagination(limit, offset),
            )
            return [Property(**row) for row in await cursor.fetchall()]

    async def type_exists(self, type_id: int) -> bool:
        async with self.cursor() as cursor:
            await cursor.execute(
                "SELECT EXISTS (SELECT 1 FROM property_types WHERE id = %s) AS found",
                (type_id,),
            )
            return (await required_row(cursor))["found"]

    async def create_type(self, name: str) -> PropertyType:
        async with self.cursor() as cursor:
            await cursor.execute(
                "INSERT INTO property_types (name) VALUES (%s) RETURNING id, name", (name,),
            )
            return PropertyType(**await required_row(cursor))

    async def special_prices(self, property_id: int, start: date, end: date) -> dict[date, Decimal]:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT stay_date, nightly_price FROM price_overrides
                WHERE property_id = %s AND stay_date >= %s AND stay_date < %s
                """,
                (property_id, start, end),
            )
            return {row["stay_date"]: row["nightly_price"] for row in await cursor.fetchall()}
