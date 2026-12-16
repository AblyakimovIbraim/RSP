"""Классификация ошибок и корреляция ответов с журналом."""

from datetime import datetime, timezone
import json
import logging
import re
from time import perf_counter
import traceback
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.controller.dto import Error, ErrorDetail, ErrorResponse
from app.domain.errors import (
    DomainError, ErrAlreadyExists, ErrConflict, ErrForbidden, ErrInvalidInput, ErrNotFound, ErrUnauthorized,
)

LOGGER = logging.getLogger("stayrent.http")
REQUEST_ID_HEADER = "X-Request-ID"
REQUEST_ID_DOC = {"schema": {"type": "string", "format": "uuid"}, "description": "Идентификатор запроса."}
DOMAIN_STATUS = {
    ErrInvalidInput: (400, "INVALID_INPUT"),
    ErrNotFound: (404, "NOT_FOUND"),
    ErrAlreadyExists: (409, "CONFLICT"),
    ErrConflict: (409, "CONFLICT"),
    ErrForbidden: (403, "FORBIDDEN"),
    ErrUnauthorized: (401, "UNAUTHORIZED"),
}
ERRORS = {
    400: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
    "4XX": {"model": ErrorResponse},
}
ACCESS_ERRORS = {
    401: {"model": ErrorResponse, "headers": {"WWW-Authenticate": {"schema": {"type": "string"}}}},
    403: {"model": ErrorResponse},
}
MALFORMED_BODY_TYPES = {
    "json_invalid", "extra_forbidden", "json_value_type", "model_attributes_type",
    "model_type", "dict_type", "int_type", "bool_type", "string_type", "list_type",
}
CREDENTIAL_URL = re.compile(r"(\b[\w+.-]+://)[^/\s]+?@")
CREDENTIAL_VALUE = re.compile(
    r"""(?i)(\b(?:password|passwd|secret|token|api[_-]?key|authorization)\b["']?\s*[:=]\s*)"""
    r"""(?:"[^"\r\n]*"|'[^'\r\n]*'|(?:Bearer|Basic)\s+\S+|[^,\s;&\]}]+)"""
)


def error_response(
    request: Request, status: int, code: str, message: str,
    details: list[ErrorDetail] | None = None, headers=None,
) -> JSONResponse:
    body = ErrorResponse(error=Error(
        code=code, message=message, details=details, requestId=request.state.request_id,
        timestamp=datetime.now(timezone.utc),
    ))
    request.state.error_code = code
    return JSONResponse(status_code=status, content=body.model_dump(mode="json", exclude_none=True), headers=headers)


def install_error_handlers(app: FastAPI, secrets: tuple[str, ...] = ()) -> None:
    generate_openapi = app.openapi

    def openapi():
        schema = generate_openapi()
        for methods in schema["paths"].values():
            for operation in methods.values():
                for response in operation.get("responses", {}).values():
                    response.setdefault("headers", {})[REQUEST_ID_HEADER] = REQUEST_ID_DOC
        return schema

    app.openapi = openapi

    def internal_error(request: Request, error: Exception) -> JSONResponse:
        stack = "".join(traceback.TracebackException.from_exception(error).format())
        authorization = request.headers.get("Authorization", "")
        password = getattr(request.state, "password", "")
        for secret in (*secrets, password, authorization, authorization.partition(" ")[2]):
            if secret:
                stack = stack.replace(secret, "[redacted]")
        stack = CREDENTIAL_URL.sub(r"\1[redacted]@", stack)
        stack = CREDENTIAL_VALUE.sub(r"\1[redacted]", stack)
        request.state.error_trace = stack.rstrip()
        return error_response(request, 500, "INTERNAL_ERROR", "internal server error")

    @app.middleware("http")
    async def identify_request(request: Request, call_next):
        started = perf_counter()
        request.state.request_id = uuid4()
        try:
            response = await call_next(request)
        except Exception as error:
            response = internal_error(request, error)
        response.headers[REQUEST_ID_HEADER] = str(request.state.request_id)
        route = request.scope.get("route")
        # Шаблон маршрута исключает произвольные значения пути и query string.
        event = {
            "requestId": str(request.state.request_id),
            "method": request.method,
            "path": getattr(route, "path", "/{unmatched}"),
            "status": response.status_code,
            "latency_ms": round((perf_counter() - started) * 1000, 3),
        }
        actor = getattr(request.state, "actor", None)
        if actor is not None:
            event["userId"] = actor.id
        code = getattr(request.state, "error_code", None)
        if code is not None:
            event["code"] = code
        trace = getattr(request.state, "error_trace", None)
        if trace is not None:
            event["trace"] = trace
        LOGGER.info("%s", json.dumps(event, ensure_ascii=False))
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, error: DomainError) -> JSONResponse:
        status, code = DOMAIN_STATUS.get(type(error), (500, "INTERNAL_ERROR"))
        if status == 500:
            return internal_error(request, error)
        headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
        return error_response(request, status, code, str(error), headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        failures = error.errors()
        malformed = any(
            entry["loc"] and entry["loc"][0] == "body" and entry["type"] in MALFORMED_BODY_TYPES
            for entry in failures
        )
        if (not malformed and any(entry["loc"] == ("body",) and entry["type"] == "missing" for entry in failures)
                and (await request.body()).strip() == b"null"):
            malformed = True

        details = []
        for entry in failures:
            source, *path = entry["loc"]
            field = ".".join(map(str, path)) if path and entry["type"] != "json_invalid" else source
            details.append(ErrorDetail(field=field, issue=entry["msg"]))
        code = "MALFORMED_JSON" if malformed else "VALIDATION_ERROR"
        message = "malformed JSON request" if malformed else "request validation failed"
        return error_response(request, 400, code, message, details)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> JSONResponse:
        if error.status_code >= 500:
            return internal_error(request, error)
        code = {401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND"}.get(
            error.status_code, "HTTP_ERROR",
        )
        return error_response(request, error.status_code, code, str(error.detail), headers=error.headers)
