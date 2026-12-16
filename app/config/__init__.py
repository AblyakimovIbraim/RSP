"""Загрузка параметров приложения из окружения и локального .env."""

from dataclasses import dataclass, field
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
    db_host: str
    db_port: int
    db_user: str
    db_password: str = field(repr=False)
    db_name: str
    db_max_conns: int
    jwt_secret: str = field(repr=False)
    jwt_ttl: int
    http_host: str = "127.0.0.1"


def load_settings() -> Settings:
    values = dotenv_values(PROJECT_ROOT / ".env", interpolate=False)

    def required(name: str) -> str:
        value = os.environ.get(name, values.get(name) or "")
        if not value.strip():
            raise ValueError(f"Укажите обязательный параметр {name}")
        return value

    def positive_integer(name: str, value: str, maximum: int) -> int:
        try:
            number = int(value)
        except ValueError:
            raise ValueError(f"{name} должен быть целым числом от 1 до {maximum}") from None
        if not 1 <= number <= maximum:
            raise ValueError(f"{name} должен быть целым числом от 1 до {maximum}")
        return number

    jwt_secret = required("JWT_SECRET")
    if len(jwt_secret.encode("utf-8")) < 32:
        raise ValueError("JWT_SECRET должен содержать не менее 32 байт")

    return Settings(
        app_name=os.environ.get("APP_NAME", values.get("APP_NAME") or "StayRent REST API"),
        environment=os.environ.get("APP_ENV", values.get("APP_ENV") or "development"),
        version=os.environ.get("APP_VERSION", values.get("APP_VERSION") or "1.0.0"),
        http_port=positive_integer("HTTP_PORT", os.environ.get("HTTP_PORT", values.get("HTTP_PORT") or "8000"), 65535),
        db_host=required("DB_HOST"),
        db_port=positive_integer("DB_PORT", required("DB_PORT"), 65535),
        db_user=required("DB_USER"),
        db_password=required("DB_PASSWORD"),
        db_name=required("DB_NAME"),
        db_max_conns=positive_integer("DB_MAX_CONNS", required("DB_MAX_CONNS"), 2147483647),
        jwt_secret=jwt_secret,
        jwt_ttl=positive_integer("JWT_TTL", required("JWT_TTL"), 86400),
        http_host=os.environ.get("HTTP_HOST", values.get("HTTP_HOST") or "127.0.0.1"),
    )
