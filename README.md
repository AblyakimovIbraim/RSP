<div align="center">

<img src="docs/stayrent-banner.svg" alt="StayRent — Short-term rental management system" width="100%" />

<br/>

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![JWT](https://img.shields.io/badge/JWT-HS256-111827?style=for-the-badge&logo=jsonwebtokens)

![Tests](https://img.shields.io/badge/Tests-76_passed-238636)
![Progress](https://img.shields.io/badge/Labs-10%2F10-0d9488)

**Серверное приложение для краткосрочной аренды недвижимости**

[Возможности](#возможности) · [Архитектура](#архитектура) · [Запуск](#быстрый-запуск) · [Тестирование](#тестирование) · [Лабораторные](#лабораторные-работы)

</div>

## О проекте

StayRent — учебный backend-проект по дисциплине «Разработка серверных приложений», вариант №4. Система объединяет гостей, арендодателей и администраторов в едином REST API.

## Возможности

- Регистрация и вход с JWT; хэширование паролей Argon2id.
- CRUD недвижимости и публичное чтение активных объектов.
- Создание, просмотр и изменение статуса бронирований.
- Расчёт и фиксация стоимости проживания на сервере.
- Проверка вместимости, дат и пересечений бронирований.
- Транзакционная защита от двойного бронирования.
- Ролевая модель доступа и проверка владельца ресурса.
- Валидация DTO, единый формат ошибок и X-Request-ID.
- Структурированный журнал HTTP-запросов с корреляцией по UUID.
- PostgreSQL с миграциями, Docker Compose и диагностический health-check.

## Архитектура

```mermaid
flowchart LR
    C[HTTP client / Swagger UI] --> A[FastAPI controllers]
    A --> S[Service layer]
    S --> R[Repositories]
    R --> D[(PostgreSQL)]
```

Приложение использует слоистую архитектуру: контроллеры обрабатывают HTTP, сервисы реализуют бизнес-правила, репозитории отвечают за доступ к данным.

```text
app/
├── config/       # Конфигурация
├── controller/   # HTTP, DTO, ошибки, аутентификация
├── database/     # Подключение к PostgreSQL
├── domain/       # Доменные модели и ошибки
├── repository/   # Интерфейсы и PostgreSQL-репозитории
├── service/      # Бизнес-логика
└── main.py       # Точка входа
migrations/       # SQL-миграции
tests/            # Автоматизированные тесты
docs/             # Документация лабораторных
openapi.yaml      # Контракт API
```

### Модель данных

| Таблица | Назначение |
| --- | --- |
| `users` | Пользователи и роли |
| `property_types` | Типы недвижимости |
| `properties` | Объекты аренды |
| `bookings` | Бронирования |
| `price_overrides` | Индивидуальные тарифы по датам |
| `availability_blocks` | Заблокированные интервалы |

Подробная схема и проектные решения: [ARCHITECTURE.md](ARCHITECTURE.md).

### Роли пользователей

| Роль | Возможности |
| --- | --- |
| `guest` | Создание, просмотр и отмена собственных бронирований |
| `host` | Управление собственным жильём и обработка заявок |
| `admin` | Создание типов жилья и управление ресурсами в рамках бизнес-правил |

Публичная регистрация доступна только для `guest` и `host`.

## Быстрый запуск

Необходимы Git, Docker с Compose и Python 3.11 для локальных тестов и настройки окружения.

```powershell
git clone https://github.com/AblyakimovIbraim/RSP.git
cd RSP
git switch lab-10
```

Для клонирования итоговой версии нужна опубликованная ветка `lab-10`. В уже открытой рабочей копии с итоговыми файлами начните с локальной настройки. Следующая команда сохраняет существующий `.env` и записывает случайные секреты только в новый файл:

```powershell
@'
from pathlib import Path
from secrets import token_hex, token_urlsafe
target = Path(".env")
if not target.exists():
    template = Path(".env.example").read_text(encoding="utf-8")
    template = template.replace("DB_PASSWORD=ReplaceWithLocalPassword", "DB_PASSWORD=" + token_hex(24))
    template = template.replace("JWT_SECRET=replace-me", "JWT_SECRET=" + token_urlsafe(48))
    with target.open("x", encoding="utf-8") as file:
        file.write(template)
'@ | py -3.11 -B -
```

Укажите свободные `HTTP_PORT` и `DB_HOST_PORT`, если стандартные порты заняты.

```powershell
docker compose up --build -d
docker compose ps -a
curl.exe -i http://127.0.0.1:8000/api/v1/health
curl.exe -i "http://127.0.0.1:8000/api/v1/properties?limit=2"
```

Приложение готово, когда `app` и `db` имеют состояние `healthy`, а `migrate` завершился с кодом `0`. Health-check возвращает `200` с `status: UP` и `db: UP`, а при недоступности PostgreSQL — `503` с `status: DOWN` и `db: DOWN`.

### Переменные окружения

| Переменная | Значение шаблона и назначение |
|---|---|
| `APP_NAME`, `APP_VERSION` | `StayRent REST API`, `1.0.0`. Название и версия API |
| `APP_ENV` | `development`. Название окружения в health-check |
| `HTTP_HOST` | `127.0.0.1` при локальном запуске. Compose задаёт внутри контейнера `0.0.0.0` |
| `HTTP_PORT` | `8000`. HTTP-порт. На хосте Compose публикует его только на loopback |
| `DB_HOST`, `DB_PORT` | `127.0.0.1:5432` для локального Python. Compose задаёт `db:5432` |
| `DB_HOST_PORT` | `5432`. Порт PostgreSQL на loopback хоста |
| `DB_USER`, `DB_NAME` | `stayrent`, `stayrent`. Пользователь и база |
| `DB_PASSWORD` | Локальный случайный пароль из латинских букв и цифр |
| `DB_MAX_CONNS` | `5`. Верхняя граница пула приложения |
| `JWT_SECRET`, `JWT_TTL` | Локальный случайный ключ от 32 байт и срок токена в секундах, `3600` в шаблоне |

| Адрес | Назначение |
| --- | --- |
| [Swagger UI](http://127.0.0.1:8000/docs) | Интерактивная документация реализованных маршрутов |
| [Health](http://127.0.0.1:8000/api/v1/health) | Проверка состояния приложения и БД |
| [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) | Сгенерированная спецификация |

При изменении HTTP_PORT используйте соответствующий порт. Миграции выполняются автоматически. Для остановки используйте `docker compose stop`; не используйте `down -v`, если необходимо сохранить данные.

## Документация API

Рабочий контракт [openapi.yaml](openapi.yaml) соответствует Swagger UI. Ранний проектный контракт с запланированными операциями сохранён в [docs/openapi-design.yaml](docs/openapi-design.yaml).

| Метод | Маршрут | Назначение |
| --- | --- | --- |
| POST | `/api/v1/auth/register` | Регистрация |
| POST | `/api/v1/auth/login` | Получение JWT |
| GET | `/api/v1/properties` | Каталог |
| POST | `/api/v1/properties` | Создание объекта |
| GET | `/api/v1/properties/{id}` | Карточка объекта |
| PUT | `/api/v1/properties/{id}` | Обновление объекта |
| DELETE | `/api/v1/properties/{id}` | Удаление объекта |
| POST | `/api/v1/bookings` | Создание бронирования |
| GET | `/api/v1/bookings/{id}` | Просмотр бронирования |
| PATCH | `/api/v1/bookings/{id}` | Изменение статуса |
| POST | `/api/v1/property-types` | Создание типа жилья (admin) |

Для защищённых операций передавайте `Authorization: Bearer <accessToken>`.

```powershell
curl.exe -i -H "Authorization: Bearer $token" "http://127.0.0.1:8000/api/v1/bookings/$bookingId"
```

Для примера получите `$token` из `accessToken` ответа входа и подставьте ID принадлежащего вам бронирования. [Пример входа в PowerShell](docs/laboratory-guide.md#лр-9-jwt-и-права-доступа).

## Тестирование

Итоговый прогон ЛР №6–10 — **76 успешных тестов**. В него входят модульные, HTTP, интеграционные и E2E-проверки с реальными JWT.

Подготовьте виртуальное окружение и зависимости:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Одна команда создаёт отдельный Compose-проект с новым томом и свободными портами, применяет миграции, запускает все тесты ЛР №6–10 и проверяет OpenAPI:

```powershell
.\.venv\Scripts\python.exe -B scripts/test_lab10.py
```

Сценарий использует отдельную `stayrent_test` и останавливает только её PostgreSQL при проверке отказа. Параметр `--no-cache` принудительно пересобирает образ, `--keep` оставляет учебный стек запущенным для снимков экрана. [Отчёт ЛР №10](docs/lab-10.md).

## Лабораторные работы

| № | Этап | Ветка | Статус |
| --- | --- | --- | --- |
| 01 | Проектирование архитектуры | [lab-01](https://github.com/AblyakimovIbraim/RSP/tree/lab-01) | Выполнено |
| 02 | OpenAPI и контракт REST API | [lab-02](https://github.com/AblyakimovIbraim/RSP/tree/lab-02) | Выполнено |
| 03 | Серверный каркас | [lab-03](https://github.com/AblyakimovIbraim/RSP/tree/lab-03) | Выполнено |
| 04 | Контейнеризация Docker | [lab-04](https://github.com/AblyakimovIbraim/RSP/tree/lab-04) | Выполнено |
| 05 | PostgreSQL и миграции | [lab-05](https://github.com/AblyakimovIbraim/RSP/tree/lab-05) | Выполнено |
| 06 | Репозитории и транзакции | [lab-06](https://github.com/AblyakimovIbraim/RSP/tree/lab-06) | Выполнено |
| 07 | Service Layer и CRUD | [lab-07](https://github.com/AblyakimovIbraim/RSP/tree/lab-07) | Выполнено |
| 08 | Валидация и обработка ошибок | [lab-08](https://github.com/AblyakimovIbraim/RSP/tree/lab-08) | Выполнено |
| 09 | JWT и ролевая модель | [lab-09](https://github.com/AblyakimovIbraim/RSP/tree/lab-09) | Выполнено |
| 10 | Тестирование и финальная сборка | [lab-10](docs/lab-10.md) | Выполнено |

Подробные команды и инструкции: [руководство по лабораторным](docs/laboratory-guide.md).

Отчёты: [ЛР 5](docs/lab-05.md) · [ЛР 6](docs/lab-06.md) · [ЛР 7](docs/lab-07.md) · [ЛР 8](docs/lab-08.md) · [ЛР 9](docs/lab-09.md) · [ЛР 10](docs/lab-10.md).

## Автор

**Аблякимов Ибраим Серверович** · И-2-23  
КИПУ имени Февзи Якубова  
Дисциплина: Разработка серверных приложений

[GitHub — AblyakimovIbraim](https://github.com/AblyakimovIbraim)
