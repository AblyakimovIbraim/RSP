"""Сборка приложения и локальный запуск Uvicorn."""

from fastapi import FastAPI
import uvicorn

from app.config import load_settings
from app.controller import create_health_router
from app.service import HealthService

settings = load_settings()
app = FastAPI(title=settings.app_name, version=settings.version)
app.include_router(create_health_router(HealthService(settings)))


if __name__ == "__main__":
    uvicorn.run(app, host=settings.http_host, port=settings.http_port)
