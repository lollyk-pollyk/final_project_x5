import pytest_asyncio


@pytest_asyncio.fixture
async def alice(alice):
    client = alice
    ids = set()

    async def track(response):
        if response.status_code == 201 and response.request.url.path.endswith(
            "/bookings"
        ):
            await response.aread()
            ids.add(response.json()["id"])

    client.event_hooks["response"].append(track)
    try:
        yield client
    finally:
        client.event_hooks["response"].remove(track)
        for bid in ids:
            result = await client.post(f"/bookings/{bid}/cancel")
            assert result.status_code in (200, 409)
