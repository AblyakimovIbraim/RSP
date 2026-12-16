<div align="center">

<img src="docs/stayrent-banner.svg" alt="StayRent — Short-term rental management system" width="100%" />

<br/>

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![JWT](https://img.shields.io/badge/JWT-HS256-111827?style=for-the-badge&logo=jsonwebtokens)

![Tests](https://img.shields.io/badge/Lab_9_tests-73_passed-238636)
![Progress](https://img.shields.io/badge/Labs-9%2F10-0d9488)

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

Необходимы Git, Docker с Compose и Python 3.11 (для локальных тестов и генерации секрета).

```powershell
git clone https://github.com/AblyakimovIbraim/RSP.git
cd RSP
Copy-Item .env.example .env
```

Копируйте шаблон только при отсутствии собственного `.env`. Укажите локальный `DB_PASSWORD` из латинских букв и цифр, свободные порты и случайный `JWT_SECRET` не короче 32 байт. Сгенерировать секрет можно локально:

```powershell
py -3.11 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Вставьте результат в локальный `.env`, установите `JWT_TTL=3600`. Не публикуйте секрет и сам файл `.env`.

```powershell
docker compose up --build -d
docker compose ps -a
curl.exe -i http://127.0.0.1:8000/api/v1/health
```

| Адрес | Назначение |
| --- | --- |
| [Swagger UI](http://127.0.0.1:8000/docs) | Интерактивная документация реализованных маршрутов |
| [Health](http://127.0.0.1:8000/api/v1/health) | Проверка состояния приложения и БД |
| [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) | Сгенерированная спецификация |

При изменении HTTP_PORT используйте соответствующий порт. Миграции выполняются автоматически. Для остановки используйте `docker compose stop`; не используйте `down -v`, если необходимо сохранить данные.

## Документация API

Проектный контракт: [openapi.yaml](openapi.yaml). Фактически доступные маршруты текущей сборки отображаются в Swagger UI.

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

## Тестирование

По результатам прогона ЛР №9 успешно выполнены **73 теста**: 54 регрессионных, 10 новых HTTP-тестов и 9 приёмочных проверок.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -B -m pytest -vv tests/test_auth_http.py tests/test_http_errors.py
```

Эти HTTP-тесты не требуют PostgreSQL. Для полного регресса и приёмочных проверок используйте отдельную тестовую базу и инструкции из [руководства по лабораторным](docs/laboratory-guide.md#лр-9-jwt-и-права-доступа).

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
| 10 | Тестирование и финальная сборка | — | Запланировано |

Подробные команды и инструкции: [руководство по лабораторным](docs/laboratory-guide.md).

## Автор

**Аблякимов Ибраим Серверович** · И-2-23  
КИПУ имени Февзи Якубова  
Дисциплина: Разработка серверных приложений

[GitHub — AblyakimovIbraim](https://github.com/AblyakimovIbraim)
