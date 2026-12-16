"""HTTP-маршруты недвижимости и бронирования."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response

from app.controller.dto import (
    BookingCreate, BookingPatch, BookingResponse, PropertyResponse, PropertyTypeCreate,
    PropertyTypeResponse, PropertyWrite,
)
from app.controller.errors import ACCESS_ERRORS, ERRORS
from app.domain.models import BookingDraft, NewProperty, User
from app.service.bookings import BookingService
from app.service.properties import PropertyService

IdPath = Annotated[int, Path(gt=0, le=2**63 - 1)]
CREATED = {201: {"headers": {"Location": {"schema": {"type": "string"}}}}}


def create_resource_router(
    properties: PropertyService, bookings: BookingService, current_actor: Callable[..., Awaitable[User]],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1", responses=ERRORS)

    Actor = Annotated[User, Depends(current_actor)]

    @router.post("/property-types", response_model=PropertyTypeResponse, status_code=201,
                 responses=ACCESS_ERRORS, tags=["Properties"])
    async def create_property_type(data: PropertyTypeCreate, actor: Actor):
        return await properties.create_type(data.name, actor)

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
