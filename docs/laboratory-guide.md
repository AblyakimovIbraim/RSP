# StayRent

Команды в разделах ЛР №1–9 описывают соответствующие этапы. Для текущей версии используйте [единый запуск ЛР №10](#лр-10-полный-запуск-и-проверка).

Серверное приложение для краткосрочной аренды недвижимости.

**Лабораторная работа №1:** проектирование архитектуры серверного приложения и предметной области.

Студент: Аблякимов Ибраим Серверович, группа И-2-23.  
Дисциплина: Разработка серверных приложений.  
Вариант: №4.

Гости могут искать жильё, узнавать стоимость и бронировать его на определённые даты. Хозяева управляют объектами, календарём и тарифами, принимают или отклоняют бронирования.

Планируемый стек: Python 3.11, FastAPI, PostgreSQL, Docker.

[Архитектура и модель данных](../ARCHITECTURE.md)

## ЛР №3. Запуск серверного каркаса

На текущем этапе работает `GET /api/v1/health`. FastAPI также предоставляет Swagger UI для реализованного маршрута. Остальные 18 операций описаны как проектный контракт в [openapi.yaml](../openapi.yaml).

Установите Python 3.11 и выполните команды из корня репозитория. Пример для Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m app.main
```

Для Linux или macOS:

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m app.main
```

При повторной настройке копируйте шаблон только при отсутствии собственного `.env`. Переменные окружения переопределяют значения из файла. Сервер слушает `127.0.0.1` на порту `HTTP_PORT` (по умолчанию `8000`).

- Health-check — [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health).
- Swagger UI — [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

## ЛР №4. Запуск в Docker

Выполните из корня проекта при запущенном Docker Engine. Для запуска нужны свободный порт `8000` на хосте и свободное имя `stayrent-lab04`.

```powershell
docker build -t stayrent:lab-04 .
docker run --name stayrent-lab04 -d -p 127.0.0.1:8000:8000 -e HTTP_PORT=8000 -e APP_ENV=development stayrent:lab-04
curl.exe -i http://127.0.0.1:8000/api/v1/health
curl.exe -fsS -o NUL -w "%{http_code}\n" http://127.0.0.1:8000/docs
docker logs stayrent-lab04
docker stop stayrent-lab04
docker rm stayrent-lab04
```

В контейнере Uvicorn слушает `0.0.0.0:8000`. Публикация порта ограничена интерфейсом `127.0.0.1` хоста. Настройки передаются через `-e`. Локальный `.env` для запуска контейнера не требуется. После удаления контейнера образ остаётся доступен для повторного запуска.

## ЛР №5. PostgreSQL и Docker Compose

Для текущей версии используйте Compose. Инструкции ЛР №3–4 выше описывают соответствующие этапы до появления обязательной базы данных.

1. Создайте `.env` из шаблона, если локального файла ещё нет. На Windows выполните `Copy-Item .env.example .env`, на Linux или macOS — `cp .env.example .env`.
2. Задайте локальный `DB_PASSWORD` из латинских букв и цифр. Значения `DB_USER` и `DB_NAME` должны состоять из латинских букв, цифр или подчёркиваний. При прямом запуске приложения на хосте укажите `DB_HOST=127.0.0.1` и `DB_PORT`, равный опубликованному `DB_HOST_PORT`.
3. Из корня проекта запустите стек и проверьте состояние:

```powershell
docker compose up --build -d
docker compose ps -a
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt" -c "SELECT version, dirty FROM schema_migrations;"'
curl.exe -i http://127.0.0.1:8000/api/v1/health
curl.exe -i http://127.0.0.1:8000/health
docker compose logs app migrate
```

Для другого `HTTP_PORT` замените порт в URL. Оба health-маршрута возвращают `200` при доступной БД и `503` при её потере. Сервис миграций успешно завершается с кодом `0`.

Для паузы выполните `docker compose stop`. Команда `docker compose down` удаляет контейнеры проекта и сохраняет том базы. Параметр `-v` удаляет том вместе с данными.

[Отчёт по ЛР №5](lab-05.md)

## ЛР №6. Репозитории и интеграционные тесты

Репозитории User, Property и Booking работают через существующий пул PostgreSQL. HTTP-маршруты остаются прежними. [Отчёт по ЛР №6](lab-06.md) описывает транзакционную проверку занятости.

Запустите Docker Compose. Если база `stayrent_test` ещё не создана, подготовьте её командами из корня проекта:

```powershell
docker compose exec -T db sh -c 'createdb -U "$POSTGRES_USER" stayrent_test'
docker compose run --rm --no-deps -e DB_NAME=stayrent_test migrate up
```

Для запуска тестов укажите опубликованный порт PostgreSQL из `DB_HOST_PORT` локального `.env`:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:TEST_DB_NAME = "stayrent_test"
$env:TEST_DB_PORT = "55432"
.\.venv\Scripts\python.exe -B -m pytest -vv tests/test_repositories.py
```

Тесты проверяют имя фактически открытой базы и удаляют синтетические записи по идентификаторам, созданным самими тестами.

## ЛР №7. Сервисы недвижимости и бронирования

ЛР №7 добавила CRUD недвижимости, создание, просмотр и смену статуса бронирования. В текущей версии защищённые маршруты используют JWT, включая тестовый экземпляр API. Актуальный запуск приведён в разделе «ЛР 9».

После подготовки `stayrent_test` по инструкциям ЛР №6 соберите приложение и запустите отдельный экземпляр API. Порт 8007 и имя контейнера должны быть свободны:

```powershell
docker compose build app
docker compose run --rm -d --no-deps --name stayrent-lab07-acceptance -p 127.0.0.1:8007:8000 -e HTTP_PORT=8000 -e APP_ENV=test -e DB_NAME=stayrent_test app
$env:TEST_DB_NAME = "stayrent_test"
$env:TEST_DB_PORT = "55432"
$env:LAB07_HTTP_PORT = "8007"
.\.venv\Scripts\python.exe -B -m pytest -vv tests/test_services.py tests/test_lab07_acceptance.py tests/test_repositories.py
docker stop stayrent-lab07-acceptance
```

Для `TEST_DB_PORT` используйте значение `DB_HOST_PORT` из локального `.env`. Тесты создают и удаляют собственные синтетические записи. Снимок запуска с результатами можно вставить в [отчёт ЛР №7](lab-07.md).

## ЛР 8. Валидация и единый формат ошибок

Ошибки возвращаются объектом `error` с полями `code`, `message`, `requestId` и `timestamp`. Для ошибок входных данных добавляется список `details` с полями `field` и `issue`. UUID в `requestId` совпадает с заголовком `X-Request-ID` и записью журнала. Некорректный JSON, неизвестные поля и неверные типы JSON дают `400 MALFORMED_JSON`, нарушения ограничений DTO и параметров — `400 VALIDATION_ERROR`, бизнес-ограничений — `400 INVALID_INPUT`.

Модульные HTTP-тесты работают без PostgreSQL:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -B -m pytest -vv tests/test_http_errors.py
```

Для приёмки подготовьте `stayrent_test` по инструкциям ЛР №6. Затем запустите учебный экземпляр API и выполните команды ниже. П9 временно останавливает сервис `db` проекта Compose и запускает его обратно. Выполняйте этот сценарий, когда допустим краткий перерыв в работе базы.

```powershell
docker compose build app
docker compose run --rm -d --no-deps --name stayrent-lab08-acceptance -p 127.0.0.1:8008:8000 -e HTTP_PORT=8000 -e APP_ENV=test -e DB_NAME=stayrent_test app
curl.exe -i http://127.0.0.1:8008/api/v1/health
$env:TEST_DB_NAME = "stayrent_test"
$env:TEST_DB_PORT = "55432"
$env:LAB07_HTTP_PORT = "8008"
$env:LAB08_HTTP_PORT = "8008"
$env:LAB08_STOP_DB = "1"
.\.venv\Scripts\python.exe -B -m pytest -vv -s tests/test_http_errors.py tests/test_services.py tests/test_repositories.py tests/test_lab07_acceptance.py tests/test_lab08_acceptance.py
docker stop stayrent-lab08-acceptance
Remove-Item Env:LAB08_STOP_DB
```

Для `TEST_DB_PORT` используйте порт из `DB_HOST_PORT`. Дождитесь HTTP 200 в проверке health перед запуском pytest. [Отчёт ЛР №8](lab-08.md) содержит результаты и места для снимков.

## ЛР 9. JWT и права доступа

Health-check, регистрация, вход и чтение активной недвижимости общедоступны. После входа передавайте `Authorization: Bearer <accessToken>`. Гость создаёт, просматривает и отменяет собственные бронирования. Хозяин управляет своим жильём и обрабатывает заявки на него. Администратор может создавать типы жилья и управлять чужими ресурсами в рамках правил перехода статусов и удаления. Публичная регистрация принимает роли `guest` и `host`.

Укажите в локальном `.env` случайный `JWT_SECRET` не короче 32 байт и `JWT_TTL` в секундах, например 3600. Следующая команда заменяет заглушку, сохраняя уже заданное значение:

```powershell
@'
from pathlib import Path
from secrets import token_urlsafe
p = Path(".env")
lines = p.read_text(encoding="utf-8").splitlines()
if not any(line.startswith("JWT_SECRET=") for line in lines):
    lines.append("JWT_SECRET=replace-me")
if "JWT_SECRET=replace-me" in lines:
    lines = ["JWT_SECRET=" + token_urlsafe(48) if line == "JWT_SECRET=replace-me" else line for line in lines]
if not any(line.startswith("JWT_TTL=") for line in lines):
    lines.append("JWT_TTL=3600")
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
'@ | py -3.11 -B -
docker compose up --build -d
```

Для запроса к собственному бронированию введите учётные данные уже зарегистрированного пользователя:

```powershell
$email = Read-Host "Email"
$password = Read-Host "Пароль" -MaskInput
$session = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/login -ContentType application/json -Body (@{ email=$email; password=$password } | ConvertTo-Json)
$bookingId = Read-Host "ID бронирования"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/bookings/$bookingId" -Headers @{ Authorization = "Bearer $($session.accessToken)" }
```

Для приёмки примените все миграции к подготовленной `stayrent_test` и запустите отдельное приложение на свободном порту 8009:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
docker compose run --rm --no-deps -e DB_NAME=stayrent_test migrate up
docker compose build app
docker compose run --rm -d --no-deps --name stayrent-lab09-acceptance -p 127.0.0.1:8009:8000 -e HTTP_PORT=8000 -e APP_ENV=test -e DB_NAME=stayrent_test app
curl.exe -i http://127.0.0.1:8009/api/v1/health
$env:TEST_DB_NAME = "stayrent_test"
$env:TEST_DB_PORT = "55432"
$env:LAB09_HTTP_PORT = "8009"
.\.venv\Scripts\python.exe -B -m pytest -vv -s tests/test_auth_http.py tests/test_lab09_acceptance.py
docker stop stayrent-lab09-acceptance
```

Подставьте в `TEST_DB_PORT` локальное значение `DB_HOST_PORT`. Для полного регресса до остановки учебного контейнера задайте `LAB07_HTTP_PORT=8009`, `LAB08_HTTP_PORT=8009`, `TEST_API_CONTAINER=stayrent-lab09-acceptance` и запустите pytest на каталоге `tests`. Если допустим краткий перерыв PostgreSQL для регрессионной проверки ЛР №8, задайте также `LAB08_STOP_DB=1`. Приёмка создаёт администратора со случайным паролем только в тестовой БД и удаляет его в конце. [Отчёт ЛР №9](lab-09.md) содержит результаты и места для снимков.

## ЛР 10. Полный запуск и проверка

Из корня репозитория подготовьте Python 3.11 и Docker Compose:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -B scripts/test_lab10.py --no-cache
```

Сценарий самостоятельно подбирает порты, создаёт учебные настройки из `.env.example` и запускает миграции, pytest и валидацию OpenAPI. Для снимков используйте параметр `--keep` и команды из [отчёта ЛР №10](lab-10.md). Параметр `--no-cache` можно опустить при обычной повторной проверке. Для текущего запуска приложения и Swagger используйте [README](../README.md#быстрый-запуск).
