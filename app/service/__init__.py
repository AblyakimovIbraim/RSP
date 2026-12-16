"""Сервис состояния приложения."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import monotonic
from typing import Literal

from app.config import Settings


@dataclass(frozen=True)
class HealthResponse:
    status: Literal["UP", "DOWN"]
    app_name: str
    version: str
    environment: str
    uptime: float
    db: Literal["UP", "DOWN"]


class HealthService:
    def __init__(self, settings: Settings, check_database: Callable[[], Awaitable[bool]]) -> None:
        self.settings = settings
        self.check_database = check_database
        self.started_at = monotonic()

    async def get_health(self) -> HealthResponse:
        state = "UP" if await self.check_database() else "DOWN"
        return HealthResponse(
            status=state,
            app_name=self.settings.app_name,
            version=self.settings.version,
            environment=self.settings.environment,
            uptime=monotonic() - self.started_at,
            db=state,
        )
