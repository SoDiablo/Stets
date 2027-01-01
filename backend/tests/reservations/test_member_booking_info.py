"""The member card of the staff booking form (#116)."""

from datetime import date

import pytest

from app.core.models import RoleName
from app.modules.assignments.models import AssignmentStatus
from app.modules.subscriptions import service as subscriptions
from tests.factories import make_assignment, make_member, make_person

URL = "/api/v1/reservations/members"


@pytest.fixture
def member(db_session):
    person = make_person(db_session, full_name="Elif Üye", phone="0532 111 22 33")
    return make_member(db_session, person, full_name="Elif Üye")


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_card_of_a_member_without_anything(client_as, role, member):
    response = client_as(role).get(f"{URL}/{member.user_id}")

    assert response.status_code == 200, response.text
    assert response.json() == {
        "user_id": member.user_id,
        "full_name": "Elif Üye",
        "email": member.email,
        "phone": "0532 111 22 33",
        "is_active": True,
        "has_overdue_assignment": False,
        "has_open_assignment_exception": False,
        "subscriptions": [],
        "makeup_hours": 0,
    }


def test_card_shows_overdue_exception_and_hours(yonetici_client, member, db_session, monkeypatch):
    person = member.person_id
    make_assignment(db_session, person_id=person, status=AssignmentStatus.GECIKMIS)
    yonetici_client.post(
        f"/api/v1/persons/{person}/assignment-exceptions", json={"reason": "Turnuva için"}
    )
    package = subscriptions.SubscriptionSummary(
        subscription_id=7,
        subscription_type=subscriptions.SubscriptionType.PAKET,
        facility_id=None,
        starts_on=date(2027, 1, 1),
        ends_on=date(2027, 1, 31),
        grace_days=3,
        package_hours=8,
        remaining_hours=5,
    )
    monkeypatch.setattr(subscriptions, "get_active_for_user", lambda *_: [package])
    monkeypatch.setattr(subscriptions, "get_makeup_hours", lambda *_: 2)

    card = yonetici_client.get(f"{URL}/{member.user_id}").json()

    assert card["has_overdue_assignment"] is True
    assert card["has_open_assignment_exception"] is True
    assert card["subscriptions"] == [
        {
            "subscription_id": 7,
            "subscription_type": "PAKET",
            "ends_on": "2027-01-31",
            "remaining_hours": 5,
        }
    ]
    assert card["makeup_hours"] == 2


def test_only_desk_staff_and_only_members(depo_client, client_as, yonetici_client, member):
    assert depo_client.get(f"{URL}/{member.user_id}").status_code == 403
    assert client_as(user=member).get(f"{URL}/{member.user_id}").status_code == 403
    staff_id = yonetici_client.get("/api/v1/auth/me").json()["user_id"]
    assert yonetici_client.get(f"{URL}/{staff_id}").status_code == 404
    assert yonetici_client.get(f"{URL}/999999").status_code == 404
