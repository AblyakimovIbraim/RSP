"""Доступ к таблице users."""

from app.domain.models import User, NewUser
from app.repository.postgres.base import PostgresRepository, pagination, required_row


class PostgresUserRepository(PostgresRepository):
    async def create(self, data: NewUser) -> User:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO users (email, password_hash, display_name, role)
                VALUES (%s, %s, %s, %s)
                RETURNING id, email, password_hash, display_name, role
                """,
                (data.email, data.password_hash, data.display_name, data.role),
            )
            return User(**await required_row(cursor))

    async def get_by_id(self, record_id: int) -> User:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT id, email, password_hash, display_name, role
                FROM users WHERE id = %s
                """,
                (record_id,),
            )
            return User(**await required_row(cursor))

    async def get_by_email(self, email: str) -> User:
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT id, email, password_hash, display_name, role
                FROM users WHERE email = %s
                """,
                (email,),
            )
            return User(**await required_row(cursor))

    async def list(self, limit: int, offset: int) -> list[User]:
        page = pagination(limit, offset)
        async with self.cursor() as cursor:
            await cursor.execute(
                """
                SELECT id, email, password_hash, display_name, role
                FROM users ORDER BY id LIMIT %s OFFSET %s
                """,
                page,
            )
            return [User(**row) for row in await cursor.fetchall()]

    async def delete(self, record_id: int) -> None:
        await self.delete_record("DELETE FROM users WHERE id = %s", record_id)
