# Лабораторная работа №6. Реализация слоя доступа к данным

**Дисциплина:** Разработка серверных приложений.
**Студент:** Аблякимов Ибраим Серверович, группа И-2-23.
**Проект:** StayRent, вариант №4.

## Цель и структура

Реализовать паттерн Repository поверх PostgreSQL и проверить CRUD-операции слоя хранения и транзакционное бронирование. Модели User, Property и Booking находятся в [app/domain/models.py](../app/domain/models.py). Входные модели описывают данные до вставки. PostgreSQL присваивает идентификатор через IDENTITY и заполняет `created_at` бронирования через `CURRENT_TIMESTAMP` при INSERT. Хеш пароля доступен для внутренних операций и исключён из представления и JSON-сериализации.

## Интерфейсы репозиториев

[Исходник](../app/repository/interfaces.py)

```python
"""Интерфейсы слоя хранения, независимые от PostgreSQL."""

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.domain.models import Booking, NewBooking, NewProperty, NewUser, Property, User


class UserRepository(Protocol):
    async def create(self, data: NewUser) -> User: ...
    async def get_by_id(self, record_id: int) -> User: ...
    async def get_by_email(self, email: str) -> User: ...
    async def list(self, limit: int, offset: int) -> list[User]: ...
    async def delete(self, record_id: int) -> None: ...


class PropertyRepository(Protocol):
    async def create(self, data: NewProperty) -> Property: ...
    async def get_by_id(self, record_id: int) -> Property: ...
    async def list(self, limit: int, offset: int) -> list[Property]: ...
    async def update(self, record_id: int, data: NewProperty) -> Property: ...
    async def delete(self, record_id: int) -> None: ...
    async def lock(self, property_id: int) -> None: ...


class BookingRepository(Protocol):
    async def create(self, data: NewBooking) -> Booking: ...
    async def get_by_id(self, record_id: int) -> Booking: ...
    async def list(self, limit: int, offset: int) -> list[Booking]: ...
    async def delete(self, record_id: int) -> None: ...
    async def has_overlap(self, property_id: int, start: date, end: date) -> bool: ...
    async def has_block_overlap(self, property_id: int, start: date, end: date) -> bool: ...


@dataclass(frozen=True)
class Repositories:
    users: UserRepository
    properties: PropertyRepository
    bookings: BookingRepository


class Transaction(Protocol):
    def __call__(self) -> AbstractAsyncContextManager[Repositories]: ...
```

## Реализация UserRepository

[Исходник](../app/repository/postgres/users.py) использует общий механизм получения курсора из [base.py](../app/repository/postgres/base.py).

```python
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
```

## Сопоставление ошибок

HTTP-коды относятся к будущим контроллерам. Репозитории возвращают доменные объекты или возбуждают исключения.

| PostgreSQL / результат | Доменная ошибка | Предлагаемый HTTP |
|---|---|---|
| Строки нет или затронуто 0 строк | `ErrNotFound` | 404 |
| 23505, нарушено уникальное ограничение | `ErrAlreadyExists` | 409 |
| 23503, нарушен внешний ключ | `ErrConflict` | 409 |
| 23514, нарушено ограничение CHECK | `ErrInvalidInput` | 400 |
| 22P02, недопустимое текстовое представление | `ErrInvalidInput` | 400 |
| Иной сбой хранения | `ErrStorage`, исходная причина сохранена в цепочке | 500 |

## Транзакционное задание

Сервис открывает транзакцию с уровнем READ COMMITTED через интерфейс единицы работы. Репозитории используют одно соединение из пула. Сервис сначала блокирует строку объекта через `SELECT … FOR UPDATE`, затем проверяет `pending` и `confirmed`, а также блокировки владельца. Сравнение границ строгое: начало одного интервала должно быть раньше конца другого, а его конец — позже начала другого. Поэтому соседние интервалы допустимы. При конфликте транзакция откатывается, при успешной вставке фиксируется.

Цена в этом задании передаётся готовой. Расчёт тарифов и проверки прав пользователя остаются будущими сервисными операциями.

## Интеграционные проверки

Все **20 из 20** тестов прошли на реальной PostgreSQL в отдельной базе `stayrent_test` с миграцией 1. Проверены создание и чтение трёх сущностей, ID и дата создания бронирования, ошибки отсутствия записи и ограничений, поиск по email, пагинация, обновление и удаление. Строка с SQL-метасимволами обработана как обычное значение и вернула `ErrNotFound`.

Для транзакционного задания подтверждены отклонение пересечения с активным бронированием и блокировкой владельца, разрешение соседних интервалов и откат ранее выполненной вставки при ошибке. Из двух конкурентных запросов на пересекающиеся даты успешен ровно один. Второй получает `ErrConflict`; в PostgreSQL остаётся одна запись этого сценария до очистки тестовых данных.

**Место для скриншота:** вставить снимок терминала с перечнем сценариев и итогом `20 passed`.

```powershell
$env:TEST_DB_NAME = "stayrent_test"
$env:TEST_DB_PORT = "55432"
.\.venv\Scripts\python.exe -B -m pytest -vv tests/test_repositories.py
```

На другой машине подставьте опубликованный порт из `DB_HOST_PORT`. Подготовка отдельной базы и зависимостей приведена в [README.md](../README.md).

## Контрольные вопросы

1. **Что даёт Repository?** Репозиторий описывает операции над доменными записями и скрывает детали SQL и соединений. HTTP-обработчик работает с сервисом, а сервис использует интерфейс хранения. Это поддерживает единое поведение при обращении к данным из разных сценариев.
2. **Что такое SQL-инъекция и как защищаться?** При инъекции пользовательский ввод становится частью инструкции SQL. Параметры передаются драйверу как значения и отделены от текста запроса. Для имён таблиц и столбцов, ключевых слов и направления сортировки выбирают заранее разрешённые варианты. Идентификаторы при обоснованной динамике экранируют средствами драйвера.
3. **Зачем преобразовывать ошибки?** SQLSTATE и диагностические сообщения привязаны к СУБД. Сервис получает стабильные ошибки приложения. Контроллер или обработчик исключений переводит их в HTTP-коды и безопасный ответ.
4. **Чем различаются SQL, Query Builder и ORM?** Ручной SQL даёт прямой контроль над запросом, но требует самостоятельно описывать параметры и преобразование строк. Query Builder собирает SQL программно и удобен для составных фильтров. ORM сопоставляет сущности с таблицами и сокращает типовой код, но требует понимать генерируемые запросы и стоимость загрузки связей.
5. **Что такое транзакция и ACID?** Атомарность означает применение группы изменений целиком, согласованность — сохранение заданных ограничений, изоляция — регламентированное взаимодействие параллельных операций, долговечность — сохранение подтверждённых изменений. Сервис открывает транзакцию и получает репозитории, связанные с одним соединением.
6. **Зачем LIMIT/OFFSET уникальный ORDER BY?** Уникальный столбец устраняет неоднозначность порядка при равных значениях. Большой OFFSET требует обработать и пропустить предшествующие строки, а изменения данных между запросами могут сдвинуть страницы. Для больших списков применяют пагинацию по последнему увиденному ключу.
7. **Как интерфейс упрощает тестирование сервиса?** Сервис можно проверить с тестовой реализацией того же интерфейса и управляемыми ответами. Интеграционные тесты отдельно проверяют конкретный драйвер, SQL, транзакции и ограничения БД.

## Вывод

Репозитории отделяют логику бронирования от PostgreSQL. Интеграционные проверки подтвердили соблюдение ограничений схемы и сериализацию пересекающихся запросов по одному объекту.
