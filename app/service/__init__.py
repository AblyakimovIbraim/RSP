"""Сервис состояния приложения."""

from dataclasses import dataclass
from time import monotonic
from typing import Literal

from app.config import Settings


@dataclass(frozen=True)
class HealthResponse:
    status: Literal["pass"]
    app_name: str
    version: str
    environment: str
    uptime: float


class HealthService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.started_at = monotonic()

    def get_health(self) -> HealthResponse:
        return HealthResponse(
            status="pass",
            app_name=self.settings.app_name,
            version=self.settings.version,
            environment=self.settings.environment,
            uptime=monotonic() - self.started_at,
        )
