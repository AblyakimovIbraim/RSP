"""HTTP-маршруты приложения."""

from fastapi import APIRouter, Response

from app.service import HealthResponse, HealthService


def create_health_router(service: HealthService) -> APIRouter:
    router = APIRouter(tags=["Health"])
    responses = {503: {"model": HealthResponse, "description": "PostgreSQL недоступна."}}

    @router.get("/api/v1/health", response_model=HealthResponse, responses=responses)
    @router.get("/health", response_model=HealthResponse, responses=responses)
    async def get_health(response: Response) -> HealthResponse:
        health = await service.get_health()
        if health.db == "down":
            response.status_code = 503
        return health

    return router
