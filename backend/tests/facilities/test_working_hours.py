"""P3-H1 (#121): working hours of an area (`opens_at`, `closes_at`), used by the booking table."""

import pytest

from tests.factories import make_facility

URL = "/api/v1/facilities"
BODY = {"name": "Tenis Kortu 1", "facility_type": "Tenis Kortu", "area_type": "TENIS"}


def hours(response) -> tuple[str, str]:
    return response.json()["opens_at"], response.json()["closes_at"]


def test_new_area_gets_the_default_or_the_given_hours(yonetici_client):
    default = yonetici_client.post(URL, json=BODY)
    given = yonetici_client.post(
        URL, json={**BODY, "name": "Kort 2", "opens_at": "09:00", "closes_at": "21:30"}
    )

    assert (default.status_code, hours(default)) == (201, ("08:00:00", "23:00:00"))
    assert (given.status_code, hours(given)) == (201, ("09:00:00", "21:30:00"))
    detail = yonetici_client.get(f"{URL}/{given.json()['facility_id']}")
    assert hours(detail) == ("09:00:00", "21:30:00")


def test_hours_can_be_changed_one_at_a_time(yonetici_client, db_session):
    path = f"{URL}/{make_facility(db_session).facility_id}"

    assert hours(yonetici_client.patch(path, json={"opens_at": "10:00"})) == (
        "10:00:00",
        "23:00:00",
    )
    assert hours(yonetici_client.patch(path, json={"name": "Yeni Ad"}))[0] == "10:00:00"


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"closes_at": "08:00"}, "closes_at"),
        ({"opens_at": "23:00"}, "closes_at"),
        ({"opens_at": None}, "opens_at"),
        ({"opens_at": "08:00+03:00"}, "opens_at"),
        ({"opens_at": "25:00"}, "opens_at"),
    ],
)
def test_invalid_hours_are_refused(yonetici_client, db_session, change, field):
    path = f"{URL}/{make_facility(db_session).facility_id}"

    response = yonetici_client.patch(path, json=change)

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]["fields"]
    assert hours(yonetici_client.get(path)) == ("08:00:00", "23:00:00")


def test_closing_before_opening_is_refused_for_a_new_area(yonetici_client):
    body = {**BODY, "opens_at": "20:00", "closes_at": "10:00"}

    assert yonetici_client.post(URL, json=body).status_code == 400
