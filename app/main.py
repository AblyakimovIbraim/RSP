"""Сборка приложения и локальный запуск Uvicorn."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
import uvicorn

from app.config import load_settings
from app.controller import create_health_router
from app.controller.errors import install_error_handlers
from app.controller.resources import create_resource_router
from app.database import Database
from app.repository.postgres import PostgresUnitOfWork
from app.service import HealthService
from app.service.bookings import BookingService
from app.service.properties import PropertyService

try:
    settings = load_settings()
except ValueError as error:
    raise SystemExit(f"Ошибка конфигурации: {error}") from None

database = Database(settings)
unit_of_work = PostgresUnitOfWork(database.pool)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with database.lifespan():
        yield


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)
install_error_handlers(app, secrets=(settings.db_password,))
app.state.repositories = unit_of_work.repositories
app.state.booking_service = BookingService(unit_of_work.transaction)
app.include_router(create_health_router(HealthService(settings, database.is_available)))
app.include_router(create_resource_router(
    PropertyService(unit_of_work.repositories.properties, unit_of_work.transaction),
    app.state.booking_service,
    unit_of_work.repositories.users,
    study_mode=settings.environment == "test" and settings.db_name == "stayrent_test",
))


if __name__ == "__main__":
    uvicorn.run(app, host=settings.http_host, port=settings.http_port)
