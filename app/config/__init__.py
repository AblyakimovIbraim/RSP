"""Загрузка параметров приложения из окружения и локального .env."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    app_name: str
    environment: str
    version: str
    http_port: int
    http_host: str = "127.0.0.1"


def load_settings() -> Settings:
    values = dotenv_values(PROJECT_ROOT / ".env", interpolate=False)
    port = os.environ.get("HTTP_PORT", values.get("HTTP_PORT") or "8000")
    try:
        http_port = int(port)
    except ValueError as exc:
        raise ValueError("HTTP_PORT должен быть целым числом от 1 до 65535") from exc
    if not 1 <= http_port <= 65535:
        raise ValueError("HTTP_PORT должен быть целым числом от 1 до 65535")

    return Settings(
        app_name=os.environ.get("APP_NAME", values.get("APP_NAME") or "StayRent REST API"),
        environment=os.environ.get("APP_ENV", values.get("APP_ENV") or "development"),
        version=os.environ.get("APP_VERSION", values.get("APP_VERSION") or "1.0.0"),
        http_port=http_port,
        http_host=os.environ.get("HTTP_HOST", values.get("HTTP_HOST") or "127.0.0.1"),
    )
