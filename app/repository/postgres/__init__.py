"""PostgreSQL-реализации и единица работы."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from app.repository.interfaces import Repositories
from app.repository.postgres.base import translate_errors
from app.repository.postgres.bookings import PostgresBookingRepository
from app.repository.postgres.properties import PostgresPropertyRepository
from app.repository.postgres.users import PostgresUserRepository


class PostgresUnitOfWork:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self.pool = pool
        self.repositories = self.bind()

    def bind(self, conn: AsyncConnection | None = None) -> Repositories:
        return Repositories(
            users=PostgresUserRepository(self.pool, conn),
            properties=PostgresPropertyRepository(self.pool, conn),
            bookings=PostgresBookingRepository(self.pool, conn),
        )

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Repositories]:
        async with translate_errors(), self.pool.connection() as conn, conn.transaction():
            await conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            yield self.bind(conn)
