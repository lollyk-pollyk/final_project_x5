import asyncio
import hashlib
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, time, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.repositories import Repository, sessions

MSK = timezone(timedelta(hours=3))
hasher = PasswordHasher()


class Problem(Exception):
    def __init__(self, code, message, field=None):
        self.code = code
        self.message = message
        self.details = (
            []
            if field is None
            else [{"field": field, "issue": "business_rule", "message": message}]
        )


@asynccontextmanager
async def transaction():
    async with sessions.begin() as session:
        yield Repository(session)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


async def login(data):
    async with transaction() as repo:
        user = await repo.account(data.username)
    if user:
        try:
            await asyncio.to_thread(hasher.verify, user.password_hash, data.password)
        except VerifyMismatchError:
            pass
        else:
            token = secrets.token_urlsafe(32)
            async with transaction() as repo:
                await repo.token(digest(token), user.id)
            return {"access_token": token}
    raise Problem("UNAUTHORIZED", "Неверный логин или пароль")


async def authenticate(token):
    if token:
        async with transaction() as repo:
            user = await repo.identity(digest(token))
            if user:
                return user
    raise Problem("UNAUTHORIZED", "Требуется авторизация")


def require_admin(user):
    if not user.admin:
        raise Problem("FORBIDDEN", "Требуются права администратора")


async def require_room(repo, rid, active=False):
    room = await repo.room(rid)
    if not room:
        raise Problem("NOT_FOUND", "Переговорка не найдена")
    if active and not room.is_active:
        raise Problem("RESOURCE_INACTIVE", "Переговорка отключена")
    return room


async def create_room(user, data):
    require_admin(user)
    async with transaction() as repo:
        return await repo.create_room(data.model_dump())


async def room(rid):
    async with transaction() as repo:
        return await require_room(repo, rid)


async def rooms(limit, offset, active, equipment):
    async with transaction() as repo:
        return await repo.rooms(
            limit, offset, active, equipment.casefold() if equipment else None
        )


async def equipment(rid):
    async with transaction() as repo:
        await require_room(repo, rid)
        return await repo.equipment(rid)


async def install(user, rid, name):
    require_admin(user)
    async with transaction() as repo:
        await require_room(repo, rid, True)
        item = await repo.install(rid, name.casefold())
        if not item:
            raise Problem("EQUIPMENT_EXISTS", "Такое оборудование уже установлено")
        return item


async def availability(rid, day):
    cursor = datetime.combine(day, time.min, MSK)
    end = cursor + timedelta(days=1)
    slots = []
    async with transaction() as repo:
        room = await require_room(repo, rid)
        if room.is_active:
            for row in await repo.occupied(rid, cursor, end):
                if cursor < row.starts_at:
                    slots.append({"starts_at": cursor, "ends_at": row.starts_at})
                cursor = row.ends_at
            if cursor < end:
                slots.append({"starts_at": cursor, "ends_at": end})
    return {"resource_id": rid, "date": day, "slots": slots}


async def bookings(uid, limit, offset, rid, state, start, end, sort):
    if start and end and start >= end:
        raise Problem("INVALID_REQUEST", "Параметр to должен быть позже from", "to")
    if sort not in ("starts_at", "-starts_at", "created_at", "-created_at"):
        raise Problem("INVALID_REQUEST", "Неизвестный порядок сортировки")
    async with transaction() as repo:
        return await repo.bookings(uid, limit, offset, rid, state, start, end, sort)


def replay(row, data):
    if any(row[k] != v for k, v in data.items()):
        raise Problem("IDEMPOTENCY_MISMATCH", "Ключ использован с другими данными")
    return dict(row, status="pending")


def validate(start, end):
    if start <= datetime.now(MSK):
        raise Problem("VALIDATION_ERROR", "Начало должно быть в будущем", "starts_at")
    if start.minute % 15 or start.second or start.microsecond:
        raise Problem(
            "VALIDATION_ERROR", "Начало должно быть кратно 15 минутам", "starts_at"
        )
    if not timedelta(minutes=15) <= end - start <= timedelta(hours=8):
        raise Problem(
            "VALIDATION_ERROR",
            "Допустимая длительность от 15 минут до 8 часов",
            "ends_at",
        )


async def create_booking(uid, key, payload, calendar):
    data = payload.model_dump()
    rid = payload.resource_id
    start = payload.starts_at.astimezone(MSK)
    end = payload.ends_at.astimezone(MSK)
    async with transaction() as repo:
        previous = await repo.previous(uid, key)
        if previous:
            return replay(previous, data)
        validate(start, end)
        await require_room(repo, rid, True)
    stale = False
    for day in sorted({start.date(), (end - timedelta(microseconds=1)).date()}):
        working, fallback = await calendar.working(day)
        if not working:
            raise Problem("NON_WORKING_DAY", "Дата приходится на выходной", "starts_at")
        stale |= fallback
    try:
        async with transaction() as repo:
            await repo.lock_user(uid)
            previous = await repo.previous(uid, key)
            if previous:
                return replay(previous, data)
            validate(start, end)
            await require_room(repo, rid, True)
            if await repo.occupied(rid, start, end):
                raise Problem("SLOT_TAKEN", "Время занято")
            if await repo.count_active(uid) >= 5:
                raise Problem(
                    "BOOKING_LIMIT_REACHED", "Достигнут лимит активных броней"
                )
            return await repo.insert(uid, key, data, stale)
    except IntegrityError as exc:
        if exc.orig.sqlstate == "23P01":
            raise Problem("SLOT_TAKEN", "Время занято") from exc
        raise


async def booking(uid, bid, target=None):
    async with transaction() as repo:
        row = await repo.booking(bid, target is not None)
        if not row:
            raise Problem("NOT_FOUND", "Бронь не найдена")
        if row.user_id != uid:
            raise Problem("FORBIDDEN", "Доступ только владельцу")
        if not target:
            return row
        if (
            row.status == "cancelled"
            or row.status == target
            or (row.status == "pending" and row.expired)
        ):
            raise Problem("INVALID_STATE", "Переход недоступен")
        return await repo.change(bid, target)


async def cleanup():
    while True:
        try:
            async with transaction() as repo:
                await repo.expire()
        except SQLAlchemyError:
            logging.exception("Ошибка автоотмены")
        await asyncio.sleep(2)
