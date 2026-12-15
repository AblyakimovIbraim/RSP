"""Асинхронный пул PostgreSQL и проверка его доступности."""

from asyncio import timeout
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from psycopg import Error
from psycopg_pool import AsyncConnectionPool, PoolTimeout

from app.config import Settings


class Database:
    def __init__(self, settings: Settings) -> None:
        self.pool = AsyncConnectionPool(
            kwargs={
                "host": settings.db_host,
                "port": settings.db_port,
                "user": settings.db_user,
                "password": settings.db_password,
                "dbname": settings.db_name,
                "connect_timeout": 3,
                "options": "-c statement_timeout=2000",
                "autocommit": True,
            },
            min_size=1,
            max_size=settings.db_max_conns,
            timeout=2,
            reconnect_timeout=60,
            check=AsyncConnectionPool.check_connection,
            open=False,
            name="stayrent",
        )

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        await self.pool.open()
        try:
            try:
                # Создание соединений повторяется рабочими задачами пула.
                await self.pool.wait(timeout=15)
                if not await self.is_available():
                    raise RuntimeError("Начальная проверка PostgreSQL не пройдена")
            except PoolTimeout:
                raise RuntimeError("PostgreSQL недоступна при запуске") from None
            yield
        finally:
            await self.pool.close(timeout=3)

    async def is_available(self) -> bool:
        try:
            async with timeout(4), self.pool.connection() as conn:
                cursor = await conn.execute("SELECT 1")
                return await cursor.fetchone() == (1,)
        except (Error, TimeoutError):
            return False
