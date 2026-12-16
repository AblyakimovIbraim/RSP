"""Сборка приложения и локальный запуск Uvicorn."""

from contextlib import asynccontextmanager
from copy import deepcopy

from fastapi import FastAPI
import uvicorn

from app.config import load_settings
from app.controller import create_health_router
from app.controller.auth import create_auth_dependency, create_auth_router
from app.controller.errors import install_error_handlers
from app.controller.resources import create_resource_router
from app.database import Database
from app.repository.postgres import PostgresUnitOfWork
from app.service import HealthService
from app.service.auth import AuthService
from app.service.bookings import BookingService
from app.service.properties import PropertyService

try:
    settings = load_settings()
except ValueError as error:
    raise SystemExit(f"Ошибка конфигурации: {error}") from None

database = Database(settings)
unit_of_work = PostgresUnitOfWork(database.pool)
auth = AuthService(unit_of_work.repositories.users, settings.jwt_secret, settings.jwt_ttl)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with database.lifespan():
        yield


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)
install_error_handlers(app, secrets=(settings.db_password, settings.jwt_secret))
app.state.repositories = unit_of_work.repositories
app.state.booking_service = BookingService(unit_of_work.transaction)
app.include_router(create_health_router(HealthService(settings, database.is_available)))
app.include_router(create_auth_router(auth))
app.include_router(create_resource_router(
    PropertyService(unit_of_work.repositories.properties, unit_of_work.transaction),
    app.state.booking_service,
    create_auth_dependency(auth),
))


if __name__ == "__main__":
    log_config = deepcopy(uvicorn.config.LOGGING_CONFIG)
    log_config["formatters"]["json_message"] = {"format": "%(message)s"}
    log_config["handlers"]["stayrent_http"] = {
        "class": "logging.StreamHandler", "formatter": "json_message", "stream": "ext://sys.stdout",
    }
    log_config["loggers"]["stayrent.http"] = {
        "handlers": ["stayrent_http"], "level": "INFO", "propagate": False,
    }
    uvicorn.run(app, host=settings.http_host, port=settings.http_port, access_log=False, log_config=log_config)
