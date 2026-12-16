"""Интеграционные тесты DAL на отдельной PostgreSQL stayrent_test."""

import asyncio
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
import os
from uuid import uuid4

import pytest

from app.config import load_settings
from app.database import Database
from app.domain.errors import ErrAlreadyExists, ErrConflict, ErrInvalidInput, ErrNotFound
from app.domain.models import Booking, NewBooking, NewProperty, NewUser
from app.repository.postgres import PostgresUnitOfWork
from app.service.bookings import BookingService


@pytest.fixture(scope="session")
def integration():
    if os.environ.get("TEST_DB_NAME") != "stayrent_test":
        pytest.fail("Для интеграционных тестов явно задайте TEST_DB_NAME=stayrent_test")
    settings = replace(
        load_settings(), db_name="stayrent_test", db_host="127.0.0.1",
        db_port=int(os.environ.get("TEST_DB_PORT", "55432")), db_max_conns=4,
    )

    async def verify(pool):
        async with pool.connection() as conn:
            assert await (await conn.execute("SELECT current_database()")).fetchone() == ("stayrent_test",)
            assert await (await conn.execute(
                "SELECT version, dirty FROM schema_migrations"
            )).fetchone() == (2, False), "Примените миграции к stayrent_test"

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        database = Database(settings)
        context = database.lifespan()
        runner.run(context.__aenter__())
        try:
            runner.run(verify(database.pool))
            yield runner, database.pool
        finally:
            runner.run(context.__aexit__(None, None, None))


class Scenario:
    def __init__(self, pool):
        self.pool = pool
        self.unit = PostgresUnitOfWork(pool)
        self.repos = self.unit.repositories
        self.service = BookingService(self.unit.transaction)
        self.marker = f"synthetic-lab06-{uuid4().hex}"
        self.user_ids = []
        self.property_id = None
        self.type_id = None

    async def sql(self, query, values=()):
        async with self.pool.connection() as conn, conn.cursor() as cursor:
            await cursor.execute(query, values)
            return await cursor.fetchall() if cursor.description else []

    def user_data(self, label, role="guest"):
        return NewUser(email=f"{self.marker}-{label}@example.invalid",
                       password_hash="synthetic-placeholder", display_name="Синтетический пользователь",
                       role=role)

    async def add_user(self, label, role="guest"):
        user = await self.repos.users.create(self.user_data(label, role))
        self.user_ids.append(user.id)
        return user

    async def prepare(self):
        self.host = await self.add_user("host", "host")
        self.guest = await self.add_user("guest")
        [(self.type_id,)] = await self.sql(
            "INSERT INTO property_types (name) VALUES (%s) RETURNING id", (self.marker,)
        )
        self.property_data = NewProperty(
            host_id=self.host.id, property_type_id=self.type_id, title="Синтетический объект",
            city="Москва", address="Тестовый адрес", max_guests=2, base_nightly_price=Decimal("3000.00"),
            weekend_markup_percent=Decimal("20.00"), is_active=True,
        )
        self.property = await self.repos.properties.create(self.property_data)
        self.property_id = self.property.id
        self.stay = NewBooking(
            property_id=self.property_id, guest_id=self.guest.id, check_in=date(2035, 1, 10),
            check_out=date(2035, 1, 13), guest_count=1, status="pending", total_price=Decimal("9000.00"),
        )

    async def cleanup(self):
        if self.property_id is not None:
            await self.sql("DELETE FROM bookings WHERE property_id = %s", (self.property_id,))
            await self.sql("DELETE FROM availability_blocks WHERE property_id = %s", (self.property_id,))
            await self.sql("DELETE FROM properties WHERE id = %s", (self.property_id,))
        if self.type_id is not None:
            await self.sql("DELETE FROM property_types WHERE id = %s", (self.type_id,))
        for user_id in self.user_ids:
            await self.sql("DELETE FROM users WHERE id = %s", (user_id,))


@pytest.fixture
def scenario(integration):
    runner, pool = integration
    case = Scenario(pool)
    try:
        runner.run(case.prepare())
        yield runner, case
    finally:
        runner.run(case.cleanup())


def test_user_create_and_read(scenario):
    runner, s = scenario
    user = runner.run(s.repos.users.get_by_id(s.guest.id))
    assert user == s.guest
    assert "password_hash" not in user.model_dump() and "synthetic-placeholder" not in repr(user)
    assert "password_hash" not in user.model_dump_json()


def test_property_create_and_read(scenario):
    runner, s = scenario
    assert runner.run(s.repos.properties.get_by_id(s.property_id)) == s.property
    assert s.property.base_nightly_price == Decimal("3000.00")


def test_booking_create_and_read(scenario):
    runner, s = scenario
    booking = runner.run(s.repos.bookings.create(s.stay))
    assert runner.run(s.repos.bookings.get_by_id(booking.id)) == booking


def test_database_generated_ids(scenario):
    runner, s = scenario
    first = runner.run(s.repos.bookings.create(s.stay))
    second = runner.run(s.repos.bookings.create(s.stay))
    assert 0 < s.host.id < s.guest.id and s.property.id > 0 and 0 < first.id < second.id


def test_database_generated_created_at(scenario):
    runner, s = scenario
    before = datetime.now(timezone.utc)
    booking = runner.run(s.repos.bookings.create(s.stay))
    assert before <= booking.created_at <= datetime.now(timezone.utc)


def test_missing_record(scenario):
    runner, s = scenario
    for repo in (s.repos.users, s.repos.properties, s.repos.bookings):
        with pytest.raises(ErrNotFound):
            runner.run(repo.get_by_id(-1))


def test_duplicate_user(scenario):
    runner, s = scenario
    with pytest.raises(ErrAlreadyExists):
        runner.run(s.repos.users.create(s.user_data("guest")))


def test_get_by_email(scenario):
    runner, s = scenario
    assert runner.run(s.repos.users.get_by_email(s.guest.email)) == s.guest


def test_stable_pagination(scenario):
    runner, s = scenario
    [(offset,)] = runner.run(s.sql("SELECT count(*) FROM users WHERE id < %s", (s.host.id,)))
    assert runner.run(s.repos.users.list(2, offset)) == [s.host, s.guest]
    assert runner.run(s.repos.users.list(1, offset + 1)) == [s.guest]
    for limit, position in [(101, 0), (0, 0), (1, -1)]:
        with pytest.raises(ErrInvalidInput):
            runner.run(s.repos.users.list(limit, position))
    [(property_offset,)] = runner.run(s.sql(
        "SELECT count(*) FROM properties WHERE id < %s", (s.property_id,),
    ))
    assert runner.run(s.repos.properties.list(1, property_offset)) == [s.property]
    booking = runner.run(s.repos.bookings.create(s.stay))
    [(booking_offset,)] = runner.run(s.sql(
        "SELECT count(*) FROM bookings WHERE id < %s", (booking.id,),
    ))
    assert runner.run(s.repos.bookings.list(1, booking_offset)) == [booking]


def test_update_property(scenario):
    runner, s = scenario
    data = s.property_data.model_copy(update={"title": "Синтетическое изменение"})
    updated = runner.run(s.repos.properties.update(s.property_id, data))
    assert updated.title == data.title
    assert runner.run(s.repos.properties.get_by_id(s.property_id)) == updated


def test_update_missing_property(scenario):
    runner, s = scenario
    with pytest.raises(ErrNotFound):
        runner.run(s.repos.properties.update(-1, s.property_data))


def test_delete_and_read(scenario):
    runner, s = scenario
    booking = runner.run(s.repos.bookings.create(s.stay))
    for repo, record_id in ((s.repos.bookings, booking.id), (s.repos.properties, s.property_id),
                            (s.repos.users, s.guest.id)):
        runner.run(repo.delete(record_id))
        with pytest.raises(ErrNotFound):
            runner.run(repo.get_by_id(record_id))
        with pytest.raises(ErrNotFound):
            runner.run(repo.delete(record_id))


def test_foreign_key_conflict(scenario):
    runner, s = scenario
    with pytest.raises(ErrConflict):
        runner.run(s.repos.bookings.create(s.stay.model_copy(update={"guest_id": -1})))
    with pytest.raises(ErrConflict):
        runner.run(s.repos.users.delete(s.host.id))


def test_check_violation(scenario):
    runner, s = scenario
    with pytest.raises(ErrInvalidInput):
        runner.run(s.repos.bookings.create(s.stay.model_copy(update={"guest_count": 0})))


def test_sql_metacharacters_as_literal_email(scenario):
    runner, s = scenario
    with pytest.raises(ErrNotFound, match="Запись не найдена"):
        runner.run(s.repos.users.get_by_email(s.guest.email + "';--"))
    assert runner.run(s.repos.users.get_by_email(s.guest.email)) == s.guest


def test_overlapping_booking(scenario):
    runner, s = scenario
    runner.run(s.repos.bookings.create(s.stay.model_copy(update={"status": "confirmed"})))
    with pytest.raises(ErrConflict):
        runner.run(s.service.create(s.stay))


def test_adjacent_bookings(scenario):
    runner, s = scenario
    first = runner.run(s.service.create(s.stay))
    on_checkout = s.stay.model_copy(update={"check_in": first.check_out, "check_out": date(2035, 1, 15)})
    second = runner.run(s.service.create(on_checkout))
    assert first.check_out == second.check_in


def test_block_overlap(scenario):
    runner, s = scenario
    runner.run(s.sql(
        "INSERT INTO availability_blocks (property_id, start_date, end_date) VALUES (%s, %s, %s)",
        (s.property_id, s.stay.check_in, s.stay.check_out),
    ))
    with pytest.raises(ErrConflict):
        runner.run(s.service.create(s.stay))


def test_transaction_rollback(scenario):
    runner, s = scenario

    async def failed_transaction():
        async with s.unit.transaction() as repos:
            await repos.bookings.create(s.stay)
            await repos.bookings.create(s.stay.model_copy(update={"guest_count": 0}))

    with pytest.raises(ErrInvalidInput):
        runner.run(failed_transaction())
    assert runner.run(s.sql("SELECT count(*) FROM bookings WHERE property_id = %s", (s.property_id,))) == [(0,)]


def test_concurrent_overlapping_bookings(scenario):
    runner, s = scenario

    async def compete():
        start = asyncio.Event()
        ready = asyncio.Queue()

        async def submit():
            ready.put_nowait(None)
            await start.wait()
            return await s.service.create(s.stay)

        tasks = [asyncio.create_task(submit()) for _ in range(2)]
        await ready.get()
        await ready.get()
        start.set()
        return await asyncio.gather(*tasks, return_exceptions=True)

    results = runner.run(compete())
    assert sum(isinstance(item, Booking) for item in results) == 1, results
    assert sum(isinstance(item, ErrConflict) for item in results) == 1, results
    assert runner.run(s.sql("SELECT count(*) FROM bookings WHERE property_id = %s", (s.property_id,))) == [(1,)]
