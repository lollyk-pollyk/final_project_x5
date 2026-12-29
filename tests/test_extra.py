import asyncio
from uuid import uuid4

import pytest

from tests.conftest import idem, slot
from tests.isolation import alice

pytestmark = pytest.mark.asyncio


def path(room):
    return f"/resources/{room['id']}/equipment"


async def test_equipment_list(admin, alice, resource):
    url = path(resource)
    assert (await alice.get(url)).json() == []
    response = await admin.post(url, json={"name": " ВКС "})
    assert response.status_code == 201
    assert response.json()["name"] == "вкс"
    assert (await alice.get(url)).json() == [response.json()]


async def test_equipment_admin_only(alice, resource):
    assert (await alice.post(path(resource), json={"name": "ВКС"})).status_code == 403


async def test_equipment_inactive(admin, inactive_resource):
    result = await admin.post(path(inactive_resource), json={"name": "Доска"})
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "RESOURCE_INACTIVE"


async def test_equipment_duplicate(admin, resource):
    results = await asyncio.gather(
        *(
            admin.post(path(resource), json={"name": name})
            for name in ("Доска", " доска ")
        )
    )
    assert sorted(r.status_code for r in results) == [201, 409]
    assert (
        next(r for r in results if r.status_code == 409).json()["error"]["code"]
        == "EQUIPMENT_EXISTS"
    )


async def test_equipment_filter(admin, alice, resource):
    name = "TV-" + uuid4().hex
    await admin.post(path(resource), json={"name": name})
    result = await alice.get(
        "/resources", params={"equipment": name.upper(), "is_active": True}
    )
    assert result.json()["data"] == [resource]


async def test_equipment_blank(admin, resource):
    assert (await admin.post(path(resource), json={"name": "  "})).status_code == 422


async def test_equipment_missing(alice):
    assert (await alice.get("/resources/999999999/equipment")).status_code == 404


async def test_parallel_replay(alice, booking_payload):
    key = idem()
    results = await asyncio.gather(
        *(alice.post("/bookings", json=booking_payload, headers=key) for _ in range(3))
    )
    assert all(r.status_code == 201 and r.json() == results[0].json() for r in results)


async def test_original_after_confirm(alice, booking_payload):
    key = idem()
    first = await alice.post("/bookings", json=booking_payload, headers=key)
    url = first.url.join(first.headers["location"] + "/confirm")
    assert (await alice.post(url)).status_code == 200
    assert (
        await alice.post("/bookings", json=booking_payload, headers=key)
    ).json() == first.json()


async def test_private_booking(alice, bob, booking_payload):
    first = await alice.post("/bookings", json=booking_payload, headers=idem())
    url = str(first.url.join(first.headers["location"]))
    assert (await bob.get(url)).status_code == 403
    assert (await bob.post(url + "/confirm")).status_code == 403
    assert (
        await bob.get(
            "/bookings", params={"resource_id": booking_payload["resource_id"]}
        )
    ).json()["data"] == []


async def test_parallel_limit(alice, resource):
    results = await asyncio.gather(
        *(
            alice.post("/bookings", json=slot(resource["id"], hour=h), headers=idem())
            for h in range(8, 14)
        )
    )
    assert sorted(r.status_code for r in results) == [201] * 5 + [409]


async def test_two_owners(alice, bob, booking_payload):
    results = await asyncio.gather(
        *(
            c.post("/bookings", json=booking_payload, headers=idem())
            for c in (alice, bob)
        )
    )
    try:
        assert sorted(r.status_code for r in results) == [201, 409]
        assert (
            next(r for r in results if r.status_code == 409).json()["error"]["code"]
            == "SLOT_TAKEN"
        )
    finally:
        if results[1].status_code == 201:
            await bob.post(
                results[1].url.join(results[1].headers["location"] + "/cancel")
            )
