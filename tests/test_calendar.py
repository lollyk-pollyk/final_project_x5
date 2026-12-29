import asyncio
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.calendar import Calendar

pytestmark = pytest.mark.asyncio
MONDAY = date(2030, 4, 1)


async def test_concurrent_calendar_requests():
    calls = []

    async def lookup(request):
        calls.append(request.url.path)
        await asyncio.sleep(0)
        return httpx.Response(200, text="1")

    async with httpx.AsyncClient(
        base_url="http://calendar", transport=httpx.MockTransport(lookup)
    ) as client:
        calendar = Calendar(client, 60)
        results = await asyncio.gather(*(calendar.working(MONDAY) for _ in range(8)))
    assert results == [(False, False)] * 8
    assert calls == ["/20300401"]


@pytest.mark.parametrize(
    "failure",
    [httpx.ReadTimeout("timeout"), httpx.ConnectError("offline"), httpx.Response(503)],
)
async def test_retry_then_success(failure, monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    client = AsyncMock(spec=httpx.AsyncClient)
    client.get.side_effect = [failure, failure, httpx.Response(200, text="0")]
    calendar = Calendar(client, 60)
    assert await calendar.working(MONDAY) == (True, False)
    assert client.get.await_count == 3
    first, second = sleep.await_args_list
    assert 0 < first.args[0] < second.args[0]


@pytest.mark.parametrize(
    "response", [httpx.Response(400), httpx.Response(200, text="100")]
)
async def test_fallback_is_not_cached(response):
    client = AsyncMock(spec=httpx.AsyncClient)
    client.get.side_effect = [response, httpx.Response(200, text="1")]
    calendar = Calendar(client, 60)
    assert await calendar.working(MONDAY) == (True, True)
    assert client.get.await_count == 1
    assert await calendar.working(MONDAY) == (False, False)


async def test_cache_expiry(monkeypatch):
    client = AsyncMock(spec=httpx.AsyncClient)
    client.get.side_effect = [
        httpx.Response(200, text="0"),
        httpx.Response(200, text="1"),
    ]
    calendar = Calendar(client, 60)
    clock = iter([10, 69, 70, 70])
    monkeypatch.setattr(
        "app.calendar.time", SimpleNamespace(monotonic=lambda: next(clock))
    )
    assert await calendar.working(MONDAY) == (True, False)
    assert await calendar.working(MONDAY) == (True, False)
    assert await calendar.working(MONDAY) == (False, False)
