# Лабораторная работа №5 — PostgreSQL, SQL-миграции и Docker Compose

**Дисциплина:** Разработка серверных приложений.
**Студент:** Аблякимов Ибраим Серверович, группа И-2-23.
**Проект:** StayRent, вариант №4.

## Цель

Развернуть PostgreSQL вместе с FastAPI, управлять схемой версионируемыми SQL-миграциями и проверить, как приложение реагирует на отключение и восстановление базы.

## ERD из лабораторной работы №1

![ERD проекта StayRent](diagrams/erd.svg)

## Листинги

### 000001_init_schema.up.sql

[Исходный файл](../migrations/000001_init_schema.up.sql)

```sql
BEGIN;

CREATE TABLE users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL UNIQUE CHECK (email <> '' AND email = lower(btrim(email))),
    password_hash text NOT NULL,
    display_name text NOT NULL CHECK (btrim(display_name) <> ''),
    role text NOT NULL CHECK (role IN ('guest', 'host'))
);

CREATE TABLE property_types (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (btrim(name) <> '')
);

CREATE TABLE properties (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    host_id bigint NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    property_type_id bigint NOT NULL REFERENCES property_types(id) ON DELETE RESTRICT,
    title text NOT NULL CHECK (btrim(title) <> ''),
    city text NOT NULL CHECK (btrim(city) <> ''),
    address text NOT NULL CHECK (btrim(address) <> ''),
    max_guests integer NOT NULL CHECK (max_guests > 0),
    base_nightly_price numeric(12,2) NOT NULL
        CHECK (base_nightly_price > 0 AND base_nightly_price <> 'NaN'::numeric),
    weekend_markup_percent numeric(5,2) NOT NULL
        CHECK (weekend_markup_percent >= 0 AND weekend_markup_percent <> 'NaN'::numeric),
    is_active boolean NOT NULL
);

CREATE TABLE bookings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id bigint NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
    guest_id bigint NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    check_in date NOT NULL,
    check_out date NOT NULL,
    guest_count integer NOT NULL CHECK (guest_count > 0),
    status text NOT NULL CHECK (status IN ('pending', 'confirmed', 'rejected', 'cancelled', 'completed')),
    total_price numeric(12,2) NOT NULL
        CHECK (total_price > 0 AND total_price <> 'NaN'::numeric),
    created_at timestamptz NOT NULL,
    CONSTRAINT bookings_valid_stay CHECK (check_in < check_out)
);

CREATE TABLE price_overrides (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id bigint NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
    stay_date date NOT NULL,
    nightly_price numeric(12,2) NOT NULL
        CHECK (nightly_price > 0 AND nightly_price <> 'NaN'::numeric),
    UNIQUE (property_id, stay_date)
);

CREATE TABLE availability_blocks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id bigint NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
    start_date date NOT NULL,
    end_date date NOT NULL,
    CONSTRAINT availability_blocks_valid_period CHECK (start_date < end_date),
    UNIQUE (property_id, start_date, end_date)
);

CREATE INDEX properties_host_id_idx ON properties (host_id);
CREATE INDEX properties_property_type_id_idx ON properties (property_type_id);
CREATE INDEX properties_city_active_idx ON properties (city, is_active);
CREATE INDEX bookings_guest_created_idx ON bookings (guest_id, created_at);
CREATE INDEX bookings_property_created_idx ON bookings (property_id, created_at);
CREATE INDEX bookings_active_stay_idx ON bookings (property_id, check_in, check_out)
    WHERE status IN ('pending', 'confirmed');

COMMIT;
```

### 000001_init_schema.down.sql

[Исходный файл](../migrations/000001_init_schema.down.sql)

```sql
BEGIN;

DROP TABLE availability_blocks;
DROP TABLE price_overrides;
DROP TABLE bookings;
DROP TABLE properties;
DROP TABLE property_types;
DROP TABLE users;

COMMIT;
```

### docker-compose.yml

[Исходный файл](../docker-compose.yml)

```yaml
name: stayrent-lab05

services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: ${DB_USER:?Set DB_USER in .env}
      POSTGRES_PASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD in .env}
      POSTGRES_DB: ${DB_NAME:?Set DB_NAME in .env}
    ports:
      - "127.0.0.1:${DB_HOST_PORT:?Set DB_HOST_PORT in .env}:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -h 127.0.0.1 -U \"$$POSTGRES_USER\" -d \"$$POSTGRES_DB\""]
      interval: 2s
      timeout: 3s
      retries: 20

  migrate:
    image: migrate/migrate:v4.18.1
    environment:
      DB_USER: ${DB_USER:?Set DB_USER in .env}
      DB_PASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD in .env}
      DB_NAME: ${DB_NAME:?Set DB_NAME in .env}
    volumes:
      - ./migrations:/migrations:ro
    depends_on:
      db:
        condition: service_healthy
    entrypoint:
      - /bin/sh
      - -ec
      - |
        case "$$DB_USER" in ''|*[!a-zA-Z0-9_]*) echo 'Invalid DB_USER' >&2; exit 1;; esac
        case "$$DB_NAME" in ''|*[!a-zA-Z0-9_]*) echo 'Invalid DB_NAME' >&2; exit 1;; esac
        case "$$DB_PASSWORD" in ''|*[!a-zA-Z0-9]*) echo 'Invalid DB_PASSWORD' >&2; exit 1;; esac
        exec migrate -path=/migrations -database "postgres://$$DB_USER:$$DB_PASSWORD@db:5432/$$DB_NAME?sslmode=disable" "$$@"
      - migrate
    command: ["up"]

  app:
    build: .
    environment:
      APP_NAME: ${APP_NAME:-StayRent REST API}
      APP_ENV: ${APP_ENV:-development}
      APP_VERSION: ${APP_VERSION:-1.0.0}
      HTTP_HOST: 0.0.0.0
      HTTP_PORT: ${HTTP_PORT:-8000}
      DB_HOST: db
      DB_PORT: "5432"
      DB_USER: ${DB_USER:?Set DB_USER in .env}
      DB_PASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD in .env}
      DB_NAME: ${DB_NAME:?Set DB_NAME in .env}
      DB_MAX_CONNS: ${DB_MAX_CONNS:?Set DB_MAX_CONNS in .env}
    ports:
      - "127.0.0.1:${HTTP_PORT:-8000}:${HTTP_PORT:-8000}"
    depends_on:
      db:
        condition: service_healthy
      migrate:
        condition: service_completed_successfully

volumes:
  pgdata:
```

## Результаты проверок

| Проверка | Фактический результат |
|---|---|
| Сборка и запуск | `docker compose up --build -d` собрал приложение. PostgreSQL получил статус `healthy`, `migrate` завершился с кодом 0, `app` запущен. На хосте использованы порты 8000 и 55432. |
| Схема | `psql\dt` показал шесть предметных таблиц и `schema_migrations`. Проверены 34 обязательных поля, шесть `bigint IDENTITY`, шесть внешних ключей `RESTRICT` и 16 индексов. Версия 1, `dirty=false`. |
| Доступность БД | Оба маршрута health вернули HTTP 200 и `db: up`. После остановки БД оба вернули 503 и `db: down`. После запуска БД основной маршрут восстановил 200 без перезапуска приложения. |
| Журналы | В журналах приложения и миграций подтверждены запуск FastAPI и применение миграции. Локальный пароль в проверенных журналах отсутствовал. |
| Ограничение | Вставка пустого `property_types.name` отклонена ограничением `property_types_name_check`. |
| Постоянство данных | Синтетическая запись `SYNTHETIC_LAB05_PERSISTENCE` сохранилась после `docker compose down` и `docker compose up -d`. |
| Откат и повторное применение | В учебной БД с единственной синтетической записью остановлено приложение. После `down 1` шесть предметных таблиц отсутствовали. После `up` они появились снова, версия 1, `dirty=false`. Запущенное приложение вернуло 200 на обоих маршрутах. |
| Конфигурация и контракт | При пустом `DB_PASSWORD` запуск прекращается с указанием имени параметра. Локальная сверка OpenAPI подтвердила 18 прежних операций и разрешение всех 147 ссылок. |

## Контрольные вопросы

1. **Зачем нужны down-миграции и чем опасен откат?** Они возвращают предыдущую структуру. Если откат удаляет таблицы, данные исчезают вместе с ними. Перед откатом рабочей БД проверяют резервную копию и совместимость версии приложения.
2. **Почему нельзя менять применённые миграции?** Разные окружения получат разные схемы при одном номере версии. Изменения оформляют новой миграцией. Golang Migrate хранит номер версии и признак `dirty` в `schema_migrations`.
3. **Зачем healthcheck при depends_on и почему нужны повторные подключения?** Порядок запуска контейнеров сам по себе не подтверждает готовность PostgreSQL. Условие `service_healthy` использует результат `pg_isready`. После старта БД может перезапуститься, поэтому приложение проверяет соединения и заменяет потерянные.
4. **Что делает pgdata?** Том хранит состояние PostgreSQL независимо от контейнера. `docker compose down` удаляет контейнеры проекта и сохраняет том. `docker compose down -v` удалит и том с данными.
5. **Чем отличается localhost от db?** Для приложения на хосте `localhost` указывает на Windows и опубликованный порт. Для приложения в контейнере `localhost` указывает на сам контейнер. Имя `db` адресует PostgreSQL внутри сети Compose.
6. **Зачем ограничивать пул?** Пул переиспользует готовые соединения. Суммарный лимит пулов всех экземпляров приложения и сторонних клиентов должен учитывать `max_connections` PostgreSQL и резерв для обслуживания.
7. **Почему секреты хранятся в .env?** Отдельный локальный файл позволяет менять пароль без правки кода и исключается из Git. В Compose остаются ссылки на переменные. Для рабочей среды предпочтительно специализированное хранилище секретов.
8. **Зачем индексы FK и как выбрать ON DELETE?** Индекс на дочернем ключе ускоряет соединения и поиск ссылок при изменении родителя. `CASCADE` удаляет зависимые строки, `RESTRICT` запрещает удаление родителя при наличии ссылок, `SET NULL` сохраняет дочерние строки и подходит для необязательного FK. В StayRent выбран `RESTRICT` для сохранения связанных записей.

## Команды для снимков экрана

Снимки в отчёт не вставлены. Здесь можно разместить собственные снимки состояния Compose, списка таблиц, версии миграции и ответа health-check. Для текущего запущенного стека выполните из корня проекта:

```powershell
docker compose ps -a
docker compose logs app migrate
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt" -c "SELECT version, dirty FROM schema_migrations;"'
curl.exe -i http://127.0.0.1:8000/api/v1/health
```

Для отдельного снимка отказа БД в этом же учебном окружении выполните `docker compose stop db`, повторите запрос, затем выполните `docker compose start db` и дождитесь HTTP 200.

## Вывод

Схема StayRent развёртывается миграциями, а данные сохраняются при штатной пересборке контейнеров. Асинхронный пул восстанавливает подключение после возврата PostgreSQL. Откат проверен на синтетических данных и удаляет строки вместе с таблицами.
