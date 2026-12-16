# StayRent

Серверное приложение для краткосрочной аренды недвижимости.

**Лабораторная работа №1:** проектирование архитектуры серверного приложения и предметной области.

Студент: Аблякимов Ибраим Серверович, группа И-2-23.  
Дисциплина: Разработка серверных приложений.  
Вариант: №4.

Гости могут искать жильё, узнавать стоимость и бронировать его на определённые даты. Хозяева управляют объектами, календарём и тарифами, принимают или отклоняют бронирования.

Планируемый стек: Python 3.11, FastAPI, PostgreSQL, Docker.

[Архитектура и модель данных](ARCHITECTURE.md)

## ЛР №3. Запуск серверного каркаса

На текущем этапе работает `GET /api/v1/health`. FastAPI также предоставляет Swagger UI для реализованного маршрута. Остальные 18 операций описаны как проектный контракт в [openapi.yaml](openapi.yaml).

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

[Отчёт по ЛР №5](docs/lab-05.md)

## ЛР №6. Репозитории и интеграционные тесты

Репозитории User, Property и Booking работают через существующий пул PostgreSQL. HTTP-маршруты остаются прежними. [Отчёт по ЛР №6](docs/lab-06.md) описывает транзакционную проверку занятости.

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

Доступны CRUD недвижимости и создание, просмотр и смена статуса бронирования. JWT запланирован для ЛР №9. Защищённые учебные маршруты принимают `X-Study-User` с идентификатором синтетического пользователя только при `APP_ENV=test` и `DB_NAME=stayrent_test`.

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

Для `TEST_DB_PORT` используйте значение `DB_HOST_PORT` из локального `.env`. Тесты создают и удаляют собственные синтетические записи. Снимок запуска с результатами можно вставить в [отчёт ЛР №7](docs/lab-07.md).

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

Для `TEST_DB_PORT` используйте порт из `DB_HOST_PORT`. Дождитесь HTTP 200 в проверке health перед запуском pytest. [Отчёт ЛР №8](docs/lab-08.md) содержит результаты и места для снимков.
