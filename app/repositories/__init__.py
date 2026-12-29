from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings

engine = create_async_engine(settings.url)
sessions = async_sessionmaker(engine)


class Repository:
    def __init__(self, session):
        self.session = session

    async def one(self, sql, **params):
        return (await self.session.execute(text(sql), params)).mappings().first()

    async def many(self, sql, **params):
        return (await self.session.execute(text(sql), params)).mappings().all()

    async def account(self, name):
        return await self.one("SELECT * FROM users WHERE username=:name", name=name)

    async def token(self, digest, user_id):
        await self.session.execute(
            text("INSERT INTO tokens(digest,user_id) VALUES (:digest,:uid)"),
            {"digest": digest, "uid": user_id},
        )

    async def identity(self, digest):
        return await self.one(
            "SELECT u.id,u.admin FROM users u JOIN tokens t ON t.user_id=u.id WHERE digest=:digest AND expires_at>now()",
            digest=digest,
        )

    async def room(self, rid):
        return await self.one("SELECT * FROM resources WHERE id=:rid", rid=rid)

    async def create_room(self, data):
        return await self.one(
            "INSERT INTO resources(name,capacity,is_active) VALUES (:name,:capacity,:is_active) RETURNING *",
            **data,
        )

    async def equipment(self, rid):
        return await self.many(
            "SELECT * FROM equipment WHERE resource_id=:rid ORDER BY name", rid=rid
        )

    async def install(self, rid, name):
        return await self.one(
            "INSERT INTO equipment(resource_id,name) VALUES (:rid,:name) ON CONFLICT DO NOTHING RETURNING *",
            rid=rid,
            name=name,
        )

    async def page(self, source, order, limit, offset, params):
        total = (await self.one("SELECT count(*) AS n FROM " + source, **params)).n
        limit = min(limit, 100)
        data = await self.many(
            f"SELECT * FROM {source} ORDER BY {order} LIMIT :limit OFFSET :offset",
            limit=limit,
            offset=offset,
            **params,
        )
        return {
            "data": data,
            "pagination": {
                "total": total,
                "limit": limit,
                "offset": offset,
                "has_more": offset + limit < total,
            },
        }

    async def rooms(self, limit, offset, active, equipment):
        source = "resources WHERE true"
        if active is not None:
            source += " AND is_active=:active"
        if equipment:
            source += (
                " AND id IN (SELECT resource_id FROM equipment WHERE name=:equipment)"
            )
        return await self.page(
            source, "id", limit, offset, {"active": active, "equipment": equipment}
        )

    async def bookings(self, uid, limit, offset, rid, state, start, end, sort):
        source = "bookings WHERE user_id=:uid"
        params = {"uid": uid}
        for key, value, expr in (
            ("rid", rid, "resource_id="),
            ("state", state, "status="),
            ("start", start, "starts_at>="),
            ("end", end, "starts_at<"),
        ):
            if value is not None:
                source += f" AND {expr}:{key}"
                params[key] = value
        order = {
            "starts_at": "starts_at,id",
            "-starts_at": "starts_at DESC,id DESC",
            "created_at": "created_at,id",
            "-created_at": "created_at DESC,id DESC",
        }[sort]
        return await self.page(source, order, limit, offset, params)

    async def occupied(self, rid, start, end):
        return await self.many(
            """SELECT starts_at,ends_at FROM bookings WHERE resource_id=:rid
        AND status <> 'cancelled' AND tstzrange(starts_at,ends_at,'[)') && tstzrange(:start,:end,'[)')
        ORDER BY starts_at""",
            rid=rid,
            start=start,
            end=end,
        )

    async def lock_user(self, uid):
        await self.one("SELECT id FROM users WHERE id=:uid FOR UPDATE", uid=uid)

    async def previous(self, uid, key):
        return await self.one(
            "SELECT * FROM bookings WHERE user_id=:uid AND idem=:key", uid=uid, key=key
        )

    async def count_active(self, uid):
        return (
            await self.one(
                "SELECT count(*) AS n FROM bookings WHERE user_id=:uid AND status <> 'cancelled' AND ends_at>clock_timestamp()",
                uid=uid,
            )
        ).n

    async def insert(self, uid, key, data, stale):
        return await self.one(
            """INSERT INTO bookings(user_id,idem,resource_id,starts_at,ends_at,comment,calendar_data_stale)
        VALUES (:uid,:key,:resource_id,:starts_at,:ends_at,:comment,:stale) RETURNING *""",
            uid=uid,
            key=key,
            stale=stale,
            **data,
        )

    async def booking(self, bid, lock):
        return await self.one(
            "SELECT *,created_at<=clock_timestamp()-interval '15 minutes' AS expired FROM bookings WHERE id=:bid"
            + (" FOR UPDATE" if lock else ""),
            bid=bid,
        )

    async def change(self, bid, state):
        return await self.one(
            "UPDATE bookings SET status=:state WHERE id=:bid RETURNING *",
            bid=bid,
            state=state,
        )

    async def expire(self):
        await self.session.execute(
            text(
                "UPDATE bookings SET status='cancelled' WHERE status='pending' AND created_at<=now()-interval '15 minutes'"
            )
        )
