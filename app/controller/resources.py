"""HTTP-маршруты недвижимости и бронирования."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from fastapi.security import APIKeyHeader

from app.controller.dto import BookingCreate, BookingPatch, BookingResponse, ErrorResponse, PropertyResponse, PropertyWrite
from app.domain.errors import ErrNotFound
from app.domain.models import BookingDraft, NewProperty, User
from app.repository.interfaces import UserRepository
from app.service.bookings import BookingService
from app.service.properties import PropertyService

IdPath = Annotated[int, Path(gt=0, le=2**63 - 1)]
ERRORS = {
    400: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
    "4XX": {"model": ErrorResponse},
}
ACCESS_ERRORS = {401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}}
CREATED = {201: {"headers": {"Location": {"schema": {"type": "string"}}}}}
study_header = APIKeyHeader(name="X-Study-User", scheme_name="StudyUser", auto_error=False)


def create_resource_router(
    properties: PropertyService, bookings: BookingService, users: UserRepository, study_mode: bool,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1", responses=ERRORS)

    async def current_actor(identifier: Annotated[str | None, Depends(study_header)]) -> User:
        if not study_mode:
            raise HTTPException(403, "Учебная идентификация отключена")
        if (identifier is None or not identifier.isascii() or not identifier.isdecimal()
                or len(identifier) > 19 or not 1 <= int(identifier) <= 2**63 - 1):
            raise HTTPException(401, "Укажите идентификатор учебного пользователя")
        try:
            return await users.get_by_id(int(identifier))
        except ErrNotFound:
            raise HTTPException(401, "Учебный пользователь не найден") from None

    Actor = Annotated[User, Depends(current_actor)]

    @router.post("/properties", response_model=PropertyResponse, status_code=201,
                 responses=ACCESS_ERRORS | CREATED, tags=["Properties"])
    async def create_property(data: PropertyWrite, actor: Actor, request: Request, response: Response):
        result = await properties.create(NewProperty(host_id=actor.id, **data.model_dump()), actor)
        response.headers["Location"] = request.url_for("get_property", id=result.id).path
        return result

    @router.get("/properties", response_model=list[PropertyResponse], tags=["Properties"])
    async def list_properties(
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
    ):
        return await properties.list(limit, offset)

    @router.get("/properties/{id}", response_model=PropertyResponse, tags=["Properties"])
    async def get_property(id: IdPath):
        return await properties.get(id)

    @router.put("/properties/{id}", response_model=PropertyResponse,
                responses=ACCESS_ERRORS, tags=["Properties"])
    async def replace_property(id: IdPath, data: PropertyWrite, actor: Actor):
        return await properties.replace(id, NewProperty(host_id=actor.id, **data.model_dump()), actor)

    @router.delete("/properties/{id}", status_code=204, response_class=Response,
                   responses=ACCESS_ERRORS, tags=["Properties"])
    async def delete_property(id: IdPath, actor: Actor) -> Response:
        await properties.delete(id, actor)
        return Response(status_code=204)

    @router.post("/bookings", response_model=BookingResponse, status_code=201,
                 responses=ACCESS_ERRORS | CREATED, tags=["Bookings"])
    async def create_booking(data: BookingCreate, actor: Actor, request: Request, response: Response):
        result = await bookings.create(BookingDraft(guest_id=actor.id, **data.model_dump()))
        response.headers["Location"] = request.url_for("get_booking", id=result.id).path
        return result

    @router.get("/bookings/{id}", response_model=BookingResponse,
                responses=ACCESS_ERRORS, tags=["Bookings"])
    async def get_booking(id: IdPath, actor: Actor):
        return await bookings.get(id, actor)

    @router.patch("/bookings/{id}", response_model=BookingResponse,
                  responses=ACCESS_ERRORS, tags=["Bookings"])
    async def patch_booking(id: IdPath, data: BookingPatch, actor: Actor):
        return await bookings.change_status(id, data.status, actor)

    return router
