"""HTTP-маршруты приложения."""

from fastapi import APIRouter

from app.service import HealthResponse, HealthService


def create_health_router(service: HealthService) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["Health"])

    @router.get("/health", response_model=HealthResponse, summary="Проверка состояния")
    def get_health() -> HealthResponse:
        return service.get_health()

    return router
