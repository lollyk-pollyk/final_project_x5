from datetime import date as Date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime

from app import schemas as s
from app import services as service

router = APIRouter(prefix="/api/v1")


async def current(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        HTTPBearer(auto_error=False)
    ),
):
    return await service.authenticate(credentials.credentials if credentials else None)


User = Annotated[object, Depends(current)]
Limit = Annotated[int, Query(ge=1)]
Offset = Annotated[int, Query(ge=0, le=2**63 - 1)]


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.post("/auth/token")
async def login(data: s.Login) -> s.Token:
    return await service.login(data)


@router.get("/resources")
async def rooms(
    user: User,
    limit: Limit = 20,
    offset: Offset = 0,
    is_active: bool | None = None,
    equipment: s.Name | None = None,
) -> s.Page[s.Room]:
    return await service.rooms(limit, offset, is_active, equipment)


@router.post("/resources", status_code=201)
async def create_room(user: User, data: s.RoomInput, response: Response) -> s.Room:
    room = await service.create_room(user, data)
    response.headers["Location"] = f"/api/v1/resources/{room.id}"
    return room


@router.get("/resources/{resource_id}")
async def room(user: User, resource_id: s.Id) -> s.Room:
    return await service.room(resource_id)


@router.get("/resources/{resource_id}/availability")
async def availability(user: User, resource_id: s.Id, date: Date) -> s.Availability:
    return await service.availability(resource_id, date)


@router.get("/resources/{resource_id}/equipment")
async def equipment(user: User, resource_id: s.Id) -> list[s.Equipment]:
    return await service.equipment(resource_id)


@router.post("/resources/{resource_id}/equipment", status_code=201)
async def install(user: User, resource_id: s.Id, data: s.EquipmentInput) -> s.Equipment:
    return await service.install(user, resource_id, data.name)


@router.get("/bookings")
async def bookings(
    user: User,
    limit: Limit = 20,
    offset: Offset = 0,
    resource_id: s.Id | None = None,
    status: s.State | None = None,
    start: AwareDatetime | None = Query(None, alias="from"),
    to: AwareDatetime | None = None,
    sort: str = "starts_at",
) -> s.Page[s.Booking]:
    return await service.bookings(
        user.id, limit, offset, resource_id, status, start, to, sort
    )


@router.post("/bookings", status_code=201)
async def create_booking(
    user: User,
    data: s.BookingInput,
    request: Request,
    response: Response,
    idempotency_key: UUID = Header(),
) -> s.Booking:
    row = await service.create_booking(
        user.id, idempotency_key, data, request.app.state.calendar
    )
    response.headers["Location"] = f"/api/v1/bookings/{row['id']}"
    return row


@router.get("/bookings/{booking_id}")
async def booking(user: User, booking_id: s.Id) -> s.Booking:
    return await service.booking(user.id, booking_id)


@router.post("/bookings/{booking_id}/confirm")
async def confirm(user: User, booking_id: s.Id) -> s.Booking:
    return await service.booking(user.id, booking_id, "confirmed")


@router.post("/bookings/{booking_id}/cancel")
async def cancel(user: User, booking_id: s.Id) -> s.Booking:
    return await service.booking(user.id, booking_id, "cancelled")
