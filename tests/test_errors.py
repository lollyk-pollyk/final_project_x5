import pytest

from tests.conftest import assert_error_shape, idem
from tests.isolation import alice as alice

pytestmark = pytest.mark.asyncio


def check_error(response, number, code, field):
    assert response.status_code == number
    body = response.json()
    assert_error_shape(body, code)
    detail = body["error"]["details"][0]
    assert detail["field"] == field
    assert detail["issue"] and detail["message"]


async def test_invalid_json(alice):
    response = await alice.post(
        "/bookings",
        headers={**idem(), "Content-Type": "application/json"},
        content=b'{"comment":"private-data",}',
    )
    check_error(response, 400, "INVALID_REQUEST", "")
    assert "private-data" not in response.text


@pytest.mark.parametrize("headers", [{}, {"Idempotency-Key": "broken"}])
async def test_invalid_key(alice, booking_payload, headers):
    response = await alice.post("/bookings", json=booking_payload, headers=headers)
    check_error(response, 422, "VALIDATION_ERROR", "Idempotency-Key")


@pytest.mark.parametrize("value", ["2030-02-30", "9999-12-31", "1893456000"])
async def test_invalid_day(alice, resource, value):
    response = await alice.get(
        f"/resources/{resource['id']}/availability", params={"date": value}
    )
    check_error(response, 422, "VALIDATION_ERROR", "date")


@pytest.mark.parametrize(
    "value", ["2030-01-01T10:00:00", "9999-12-31T23:45:00Z", 1893456000]
)
async def test_invalid_start(alice, booking_payload, value):
    response = await alice.post(
        "/bookings", json={**booking_payload, "starts_at": value}, headers=idem()
    )
    check_error(response, 422, "VALIDATION_ERROR", "starts_at")


async def test_reverse_range(alice):
    params = {"from": "2030-01-02T10:00:00Z", "to": "2030-01-02T11:00:00+03:00"}
    response = await alice.get("/bookings", params=params)
    check_error(response, 400, "INVALID_REQUEST", "to")


async def test_unknown_path(anon):
    response = await anon.get("/unknown")
    assert response.status_code == 404
    assert_error_shape(response.json(), "NOT_FOUND")


async def test_invalid_method(anon):
    response = await anon.post("/health")
    assert response.status_code == 405
    assert "GET" in response.headers["allow"]
    assert_error_shape(response.json(), "INVALID_REQUEST")
