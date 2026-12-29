import pytest

from tests.conftest import MSK, assert_error_shape, idem, next_working_day, slot
from tests.isolation import alice


@pytest.fixture
def booking_payload(request, resource):
    day = next_working_day(35 if "calendar" in request.fixturenames else 7)
    return slot(resource["id"], day=day)


__all__ = ["MSK", "assert_error_shape", "idem", "next_working_day", "slot"]
