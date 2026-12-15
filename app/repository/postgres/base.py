"""Получение курсора и преобразование ошибок PostgreSQL."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from psycopg import AsyncConnection, AsyncCursor, Error
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool, PoolTimeout

from app.domain.errors import ErrAlreadyExists, ErrConflict, ErrInvalidInput, ErrNotFound, ErrStorage

ERRORS = {
    "23505": (ErrAlreadyExists, "Запись уже существует"),
    "23503": (ErrConflict, "Нарушена ссылочная целостность"),
    "23514": (ErrInvalidInput, "Данные нарушают ограничение"),
    "22P02": (ErrInvalidInput, "Недопустимый формат данных"),
}


@asynccontextmanager
async def translate_errors() -> AsyncIterator[None]:
    try:
        yield
    except (Error, PoolTimeout) as error:
        mapped = ERRORS.get(error.sqlstate)
        if mapped is not None:
            kind, message = mapped
            raise kind(message) from None
        raise ErrStorage("Ошибка доступа к данным") from error


def pagination(limit: int, offset: int) -> tuple[int, int]:
    if not 1 <= limit <= 100 or not 0 <= offset <= 9223372036854775807:
        raise ErrInvalidInput("Требуются limit от 1 до 100 и неотрицательный offset в диапазоне bigint")
    return limit, offset


class PostgresRepository:
    def __init__(self, pool: AsyncConnectionPool, connection: AsyncConnection | None = None) -> None:
        self.pool = pool
        self.connection = connection

    @asynccontextmanager
    async def cursor(self) -> AsyncIterator[AsyncCursor[DictRow]]:
        async with translate_errors():
            if self.connection is not None:
                async with self.connection.cursor(row_factory=dict_row) as cursor:
                    yield cursor
            else:
                async with self.pool.connection() as conn, conn.cursor(row_factory=dict_row) as cursor:
                    yield cursor

    async def delete_record(self, query: str, record_id: int) -> None:
        async with self.cursor() as cursor:
            await cursor.execute(query, (record_id,))
            if cursor.rowcount == 0:
                raise ErrNotFound("Запись не найдена")


async def required_row(cursor: AsyncCursor[DictRow]) -> DictRow:
    row = await cursor.fetchone()
    if row is None:
        raise ErrNotFound("Запись не найдена")
    return row
