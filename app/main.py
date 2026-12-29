import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from uuid import uuid4

import httpx
import yaml
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.calendar import Calendar
from app.config import settings
from app.repositories import engine
from app.routers import router
from app.services import Problem, cleanup


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(
        base_url=settings.calendar_base_url, timeout=httpx.Timeout(2, connect=1)
    ) as client:
        app.state.calendar = Calendar(client, settings.calendar_cache_seconds)
        task = asyncio.create_task(cleanup())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            await engine.dispose()


app = FastAPI(lifespan=lifespan)
app.include_router(router)
contract = yaml.safe_load(Path("openapi.yaml").read_text(encoding="utf8"))
app.openapi = lambda: contract


def error(number, code, message, details=()):
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "details": details,
                "request_id": uuid4().hex,
            }
        },
        status_code=number,
    )


@app.exception_handler(Problem)
async def domain(request, exc):
    codes = {
        "INVALID_REQUEST": 400,
        "UNAUTHORIZED": 401,
        "FORBIDDEN": 403,
        "NOT_FOUND": 404,
        "VALIDATION_ERROR": 422,
        "NON_WORKING_DAY": 422,
    }
    return error(codes.get(exc.code, 409), exc.code, exc.message, exc.details)


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    details = [
        {
            "field": ".".join(map(str, e["loc"][1:])),
            "issue": e["type"],
            "message": e["msg"],
        }
        for e in exc.errors()
    ]
    return error(422, "VALIDATION_ERROR", "Некорректные данные", details)


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error(exc.status_code, "INVALID_REQUEST", "Запрос не поддерживается")


@app.exception_handler(Exception)
async def internal(request, exc):
    return error(500, "INTERNAL_ERROR", "Внутренняя ошибка")
