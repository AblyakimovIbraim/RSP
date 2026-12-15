"""Сборка приложения и локальный запуск Uvicorn."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
import uvicorn

from app.config import load_settings
from app.controller import create_health_router
from app.database import Database
from app.service import HealthService

try:
    settings = load_settings()
except ValueError as error:
    raise SystemExit(f"Ошибка конфигурации: {error}") from None

database = Database(settings)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with database.lifespan():
        yield


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)
app.include_router(create_health_router(HealthService(settings, database.is_available)))


if __name__ == "__main__":
    uvicorn.run(app, host=settings.http_host, port=settings.http_port)
