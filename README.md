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
