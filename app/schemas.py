from datetime import date, datetime
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

Id = Annotated[int, Field(gt=0, le=2**63 - 1)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
State = Literal["pending", "confirmed", "cancelled"]


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class RoomInput(BaseModel):
    name: Name
    capacity: int = Field(ge=1, le=500, strict=True)
    is_active: bool = True


class Room(RoomInput):
    id: int
    created_at: datetime


class EquipmentInput(BaseModel):
    name: Name


class Equipment(EquipmentInput):
    id: int
    resource_id: int


class Slot(BaseModel):
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class Availability(BaseModel):
    resource_id: int
    date: date
    slots: list[Slot]


class BookingInput(Slot):
    resource_id: Id
    comment: str | None = Field(None, max_length=500)


class Booking(BookingInput):
    id: int
    user_id: int
    status: State
    created_at: datetime
    calendar_data_stale: bool


class Pagination(BaseModel):
    total: int
    offset: int
    limit: int
    has_more: bool


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    data: list[T]
    pagination: Pagination
