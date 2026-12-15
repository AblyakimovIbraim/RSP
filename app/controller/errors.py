"""Единый формат ошибок HTTP."""

from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.controller.dto import ErrorResponse
from app.domain.errors import (
    DomainError, ErrAlreadyExists, ErrConflict, ErrForbidden, ErrInvalidInput, ErrNotFound,
)

DOMAIN_STATUS = {
    ErrInvalidInput: (400, "INVALID_INPUT"),
    ErrNotFound: (404, "NOT_FOUND"),
    ErrAlreadyExists: (409, "ALREADY_EXISTS"),
    ErrConflict: (409, "CONFLICT"),
    ErrForbidden: (403, "FORBIDDEN"),
}


def error_response(status: int, code: str, message: str, headers=None) -> JSONResponse:
    body = ErrorResponse(code=code, message=message, timestamp=datetime.now(timezone.utc))
    return JSONResponse(status_code=status, content=body.model_dump(mode="json"), headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(_request: Request, error: DomainError) -> JSONResponse:
        status, code = DOMAIN_STATUS.get(type(error), (500, "INTERNAL_ERROR"))
        message = str(error) if status != 500 else "Внутренняя ошибка сервера"
        return error_response(status, code, message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return error_response(400, "INVALID_INPUT", "Некорректные данные запроса")

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, error: HTTPException) -> JSONResponse:
        code = {401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND"}.get(
            error.status_code, "HTTP_ERROR",
        )
        return error_response(error.status_code, code, str(error.detail), error.headers)

    @app.exception_handler(Exception)
    async def unexpected_error(_request: Request, _error: Exception) -> JSONResponse:
        return error_response(500, "INTERNAL_ERROR", "Внутренняя ошибка сервера")
