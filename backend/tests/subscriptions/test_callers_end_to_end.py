"""[P3-L1] #125 — the other modules' flows with the real subscription functions (no mocks).

Booking uses an hour (P3-H1), a free cancellation gives it back (P3-H2), a closure gives a
make-up hour (P3-Hi3), an unlimited subscription opens the fitness area (P3-K4), the member card
and "Aboneliğim" show the subscription, and the Abonelikler report lists it (P3-L5).
"""

from datetime import date, datetime

import pytest

from app.core.models import RoleName
from app.core.time import frozen_time
from app.modules.access import entry_rules
from app.modules.facilities.facilities.models import AreaType
from app.modules.subscriptions import service
from app.modules.subscriptions.models import CreditMovementType, CreditPool, SubscriptionType
from tests.factories import make_credit_movement, make_facility, make_member, make_subscription

NOW = datetime(2027, 1, 4, 9, 30)  # Monday 12:30 in Istanbul
TUESDAY = "2027-01-05T18:00:00Z"  # 21:00 local, more than 6 hours ahead
PERIOD = {"starts_on": date(2027, 1, 1), "ends_on": date(2027, 1, 31)}


@pytest.fixture(autouse=True)
def _clock():
    with frozen_time(NOW):
        yield


@pytest.fixture
def court(db_session):
    return make_facility(db_session, name="Tenis Kortu 1", area_type=AreaType.TENIS)


def package(session, member, hours: int):
    item = make_subscription(
        session, member, subscription_type=SubscriptionType.PAKET, package_hours=hours, **PERIOD
    )
    make_credit_movement(
        session,
        member,
        pool=CreditPool.PAKET,
        subscription_id=item.subscription_id,
        movement_type=CreditMovementType.PAKET,
        hours=hours,
    )
    return item


def left(session, member) -> int:
    [summary] = [
        item
        for item in service.get_active_for_user(session, member.user_id)
        if item.subscription_type == SubscriptionType.PAKET
    ]
    return summary.remaining_hours


def test_booking_uses_an_hour_and_a_free_cancellation_gives_it_back(client_as, db_session, court):
    member = make_member(db_session)
    package(db_session, member, 2)
    api = client_as(user=member)

    booked = api.post(
        "/api/v1/reservations", json={"facility_id": court.facility_id, "starts_at": TUESDAY}
    )
    assert booked.status_code == 201, booked.text
    assert left(db_session, member) == 1

    cancelled = api.post(f"/api/v1/me/reservations/{booked.json()['reservation_id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["credit_returned"] is True
    assert left(db_session, member) == 2


def test_a_cancelled_make_up_hour_goes_back_to_the_make_up_pool(client_as, db_session, court):
    member = make_member(db_session)
    package(db_session, member, 2)
    make_credit_movement(db_session, member, hours=1)  # TELAFI
    api = client_as(user=member)

    booked = api.post(
        "/api/v1/reservations", json={"facility_id": court.facility_id, "starts_at": TUESDAY}
    )
    assert service.get_makeup_hours(db_session, member.user_id) == 0
    api.post(f"/api/v1/me/reservations/{booked.json()['reservation_id']}/cancel")

    assert service.get_makeup_hours(db_session, member.user_id) == 1
    assert left(db_session, member) == 2


def test_an_empty_package_refuses_the_booking(client_as, db_session, court):
    member = make_member(db_session)
    package(db_session, member, 1)
    api = client_as(user=member)
    first = api.post(
        "/api/v1/reservations", json={"facility_id": court.facility_id, "starts_at": TUESDAY}
    )
    assert first.status_code == 201

    second = api.post(
        "/api/v1/reservations",
        json={"facility_id": court.facility_id, "starts_at": "2027-01-05T17:00:00Z"},
    )

    assert second.status_code == 409
    assert "saat hakkı kalmadı" in second.json()["error"]["message"]


def test_a_closure_gives_one_make_up_hour(client_as, db_session, court):
    member = make_member(db_session)
    package(db_session, member, 2)
    client_as(user=member).post(
        "/api/v1/reservations", json={"facility_id": court.facility_id, "starts_at": TUESDAY}
    )

    closed = client_as(RoleName.YONETICI).post(
        "/api/v1/reservations/closures",
        json={
            "facility_id": court.facility_id,
            "starts_at": "2027-01-05T15:00:00Z",
            "ends_at": "2027-01-05T20:00:00Z",
            "reason": "Aydınlatma arızası",
        },
    )

    assert closed.status_code in (200, 201), closed.text
    assert service.get_makeup_hours(db_session, member.user_id) == 1


def test_an_unlimited_subscription_opens_the_fitness_area(db_session):
    member = make_member(db_session)
    fitness = make_facility(db_session, name="Fitness Salonu", area_type=AreaType.FITNESS)
    assert not entry_rules.entry_decision(db_session, member.user_id, fitness.facility_id).accepted

    make_subscription(db_session, member, **PERIOD)

    assert entry_rules.entry_decision(db_session, member.user_id, fitness.facility_id).accepted


def test_the_member_card_my_page_and_the_report_show_the_subscription(client_as, db_session):
    member = make_member(db_session, full_name="Elif Şahin")
    package(db_session, member, 8)
    make_credit_movement(db_session, member, hours=1)

    card = client_as(RoleName.TEKNIK_PERSONEL).get(f"/api/v1/reservations/members/{member.user_id}")
    mine = client_as(user=member).get("/api/v1/me/subscriptions")
    report = client_as(RoleName.YONETICI).get("/api/v1/reports/subscriptions")

    assert card.status_code == 200, card.text
    assert [s["remaining_hours"] for s in card.json()["subscriptions"]] == [8]
    assert card.json()["makeup_hours"] == 1
    assert [s["remaining_hours"] for s in mine.json()["subscriptions"]] == [8]
    assert mine.json()["makeup_hours"] == 1
    assert report.status_code == 200, report.text
    assert "Elif Şahin" in report.text
