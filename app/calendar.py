import asyncio
import random
import time

import httpx


class Calendar:
    def __init__(self, client: httpx.AsyncClient, cache_seconds: int):
        self.client = client
        self.cache_seconds = cache_seconds
        self.cache = {}
        self.locks = [asyncio.Lock() for _ in range(64)]

    async def working(self, day):
        async with self.locks[day.toordinal() % 64]:
            cached = self.cache.get(day)
            if cached and cached[0] > time.monotonic():
                return cached[1], False
            for attempt in range(3):
                try:
                    response = await self.client.get(day.strftime("%Y%m%d"))
                except (
                    httpx.TimeoutException,
                    httpx.NetworkError,
                    httpx.RemoteProtocolError,
                ):
                    pass
                except httpx.HTTPError:
                    break
                else:
                    if response.status_code == 200 and response.text.strip() in (
                        "0",
                        "1",
                    ):
                        result = response.text.strip() == "0"
                        self.cache[day] = (
                            time.monotonic() + self.cache_seconds,
                            result,
                        )
                        return result, False
                    if not response.is_server_error:
                        break
                if attempt < 2:
                    await asyncio.sleep(0.15 * 2**attempt + random.uniform(0, 0.1))
            return day.weekday() < 5, True
