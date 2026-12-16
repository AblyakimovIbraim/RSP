"""Публичные маршруты регистрации и входа, зависимость Bearer JWT."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.controller.dto import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.controller.errors import ACCESS_ERRORS, ERRORS
from app.domain.errors import ErrUnauthorized
from app.domain.models import User
from app.service.auth import AuthService

bearer = HTTPBearer(scheme_name="bearerAuth", bearerFormat="JWT", auto_error=False)


def create_auth_dependency(auth: AuthService) -> Callable[..., Awaitable[User]]:
    async def current_actor(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> User:
        if credentials is None:
            raise ErrUnauthorized("Требуется действительный токен доступа")
        actor = await auth.authenticate(credentials.credentials)
        request.state.actor = actor
        return actor

    return current_actor


def create_auth_router(auth: AuthService) -> APIRouter:
    router = APIRouter(prefix="/api/v1/auth", tags=["Auth"], responses=ERRORS)

    @router.post("/register", status_code=201, response_model=UserResponse)
    async def register(data: RegisterRequest, request: Request) -> User:
        password = data.password.get_secret_value()
        request.state.password = password
        return await auth.register(data.email, password, data.display_name, data.role)

    @router.post("/login", response_model=TokenResponse, responses={401: ACCESS_ERRORS[401]})
    async def login(data: LoginRequest, request: Request) -> TokenResponse:
        password = data.password.get_secret_value()
        request.state.password = password
        token = await auth.login(data.email, password)
        return TokenResponse(accessToken=token)

    return router
