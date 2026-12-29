import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
)
from pydantic_core import PydanticCustomError


def check_day(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        raise PydanticCustomError("date_format", "Укажите дату в формате ГГГГ-ММ-ДД")
    return value


def check_timestamp(value):
    if not isinstance(value, str) or not re.match(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt]", value
    ):
        raise PydanticCustomError(
            "datetime_format", "Укажите дату и время в формате ISO 8601"
        )
    return value


def check_range(value):
    try:
        value.astimezone(timezone.utc)
        value.astimezone(timezone(timedelta(hours=3)))
    except OverflowError as exc:
        raise PydanticCustomError(
            "datetime_range", "Время выходит за допустимые границы"
        ) from exc
    return value


Day = Annotated[date, BeforeValidator(check_day), Field(lt=date.max)]
Timestamp = Annotated[
    AwareDatetime, BeforeValidator(check_timestamp), AfterValidator(check_range)
]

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


class BookingInput(BaseModel):
    starts_at: Timestamp
    ends_at: Timestamp
    resource_id: Id
    comment: str | None = Field(None, max_length=500)


class Booking(Slot):
    resource_id: Id
    comment: str | None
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
