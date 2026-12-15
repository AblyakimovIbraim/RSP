"""Сервис состояния приложения."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import monotonic
from typing import Literal

from app.config import Settings


@dataclass(frozen=True)
class HealthResponse:
    status: Literal["pass", "fail"]
    app_name: str
    version: str
    environment: str
    uptime: float
    db: Literal["up", "down"]


class HealthService:
    def __init__(self, settings: Settings, check_database: Callable[[], Awaitable[bool]]) -> None:
        self.settings = settings
        self.check_database = check_database
        self.started_at = monotonic()

    async def get_health(self) -> HealthResponse:
        available = await self.check_database()
        return HealthResponse(
            status="pass" if available else "fail",
            app_name=self.settings.app_name,
            version=self.settings.version,
            environment=self.settings.environment,
            uptime=monotonic() - self.started_at,
            db="up" if available else "down",
        )
