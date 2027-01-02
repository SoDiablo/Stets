"""Member panel (P3-K2). reservations / subscriptions are replaced by fakes with the agreed
signatures until P3-H1, H2, L1 and L2 fill the stubs."""

from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.models import RoleName
from app.core.time import frozen_time
from app.modules.reservations import service as reservations
from app.modules.reservations.service import (
    EquipmentRequestStatus,
    EquipmentRequestSummary,
    ReservationStatus,
    ReservationSummary,
)
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions.service import PaymentStatus, SubscriptionSummary, SubscriptionType
from tests.factories import make_facility, make_member, make_subscription

URL = "/api/v1/me"
NOW = datetime(2027, 1, 5, 12)


@pytest.fixture
def member(db_session: Session):
    return make_member(db_session, full_name="Elif Şahin")


def booking(number: int, starts_in_hours: float, status=ReservationStatus.AKTIF, **values):
    starts_at = NOW + timedelta(hours=starts_in_hours)
    return ReservationSummary(
        number, 1, "Tenis Kortu 1", starts_at, starts_at + timedelta(hours=1), status, **values
    )


def fake_reservations(monkeypatch, member, *items: ReservationSummary):
    monkeypatch.setattr(
        reservations,
        "list_for_user",
        lambda _session, user_id: list(items) if user_id == member.user_id else [],
    )


def fake_subscriptions(monkeypatch, member, *items: SubscriptionSummary, makeup: int = 0):
    own = lambda user_id: user_id == member.user_id  # noqa: E731
    monkeypatch.setattr(
        subscriptions,
        "get_active_for_user",
        lambda _s, user_id: list(items) if own(user_id) else [],
    )
    monkeypatch.setattr(
        subscriptions, "get_makeup_hours", lambda _s, user_id: makeup if own(user_id) else 0
    )


@pytest.mark.parametrize("role", [r for r in RoleName if r != RoleName.UYE])
def test_only_members_have_a_panel(client_as, role):
    client = client_as(role)

    for method, path in (
        ("GET", "/reservations"),
        ("POST", "/reservations/1/cancel"),
        ("GET", "/subscriptions"),
    ):
        assert client.request(method, f"{URL}{path}").status_code == 403


def test_a_new_member_sees_empty_lists(client_as, member):
    client = client_as(user=member)

    assert client.get(f"{URL}/reservations").json() == {"upcoming": [], "past": []}
    assert client.get(f"{URL}/subscriptions").json() == {"subscriptions": [], "makeup_hours": 0}


def test_reservations_are_split_into_upcoming_and_past(client_as, member, monkeypatch):
    fake_reservations(
        monkeypatch,
        member,
        booking(1, -48, ReservationStatus.GELMEDI),
        booking(2, -24, ReservationStatus.TAMAMLANDI),
        booking(3, -1),  # ended this second; the status job has not run yet
        booking(4, -0.5),  # running
        booking(5, 3),
        booking(6, 24, ReservationStatus.IPTAL),
        booking(7, 48),
    )

    with frozen_time(NOW):
        body = client_as(user=member).get(f"{URL}/reservations").json()

    assert [r["reservation_id"] for r in body["upcoming"]] == [4, 5, 7]
    assert [r["reservation_id"] for r in body["past"]] == [6, 3, 2, 1]
    assert [r["can_cancel"] for r in body["upcoming"]] == [False, True, True]
    assert not any(r["can_cancel"] for r in body["past"])


def test_a_reservation_shows_its_details(client_as, member, monkeypatch):
    fake_reservations(
        monkeypatch,
        member,
        booking(
            1,
            8,
            ReservationStatus.ERTELENDI,
            status_reason="Yoğun yağış",
            equipment=(
                EquipmentRequestSummary("Tenis Raketi", 4, 3, EquipmentRequestStatus.ATANDI),
            ),
        ),
    )

    with frozen_time(NOW):
        body = client_as(user=member).get(f"{URL}/reservations").json()

    assert body["past"] == [
        {
            "reservation_id": 1,
            "facility_name": "Tenis Kortu 1",
            "starts_at": "2027-01-05T20:00:00Z",
            "ends_at": "2027-01-05T21:00:00Z",
            "status": "ERTELENDI",
            "status_reason": "Yoğun yağış",
            "can_cancel": False,
            "free_cancel_until": "2027-01-05T14:00:00Z",
            "equipment": [
                {
                    "equipment_name": "Tenis Raketi",
                    "requested_qty": 4,
                    "approved_qty": 3,
                    "status": "ATANDI",
                }
            ],
        }
    ]


def test_only_the_newest_past_reservations_are_sent(client_as, member, monkeypatch):
    fake_reservations(
        monkeypatch,
        member,
        *(booking(n, n - 100, ReservationStatus.TAMAMLANDI) for n in range(1, 61)),
    )

    with frozen_time(NOW):
        past = client_as(user=member).get(f"{URL}/reservations").json()["past"]

    assert [r["reservation_id"] for r in past] == list(range(60, 10, -1))


def test_members_never_see_each_others_records(client_as, db_session, member, monkeypatch):
    fake_reservations(monkeypatch, member, booking(1, 8))
    fake_subscriptions(monkeypatch, member, makeup=2)
    other = client_as(user=make_member(db_session))

    assert other.get(f"{URL}/reservations").json() == {"upcoming": [], "past": []}
    assert other.get(f"{URL}/subscriptions").json()["makeup_hours"] == 0


@pytest.mark.parametrize("returned", [True, False])
def test_cancel_acts_as_the_logged_in_member(client_as, member, monkeypatch, returned):
    calls = []

    def cancel(_session, actor, reservation_id):
        calls.append((actor.user_id, reservation_id))
        return returned

    monkeypatch.setattr(reservations, "cancel", cancel)

    response = client_as(user=member).post(f"{URL}/reservations/7/cancel")

    assert (response.status_code, response.json()) == (200, {"credit_returned": returned})
    assert calls == [(member.user_id, 7)]


def test_a_refused_cancel_reaches_the_member(client_as, member, monkeypatch):
    def cancel(*_args):
        raise ConflictError("Başlamış randevu iptal edilemez.")

    monkeypatch.setattr(reservations, "cancel", cancel)

    response = client_as(user=member).post(f"{URL}/reservations/7/cancel")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Başlamış randevu iptal edilemez."


def test_an_unknown_reservation_is_404(client_as, member):
    assert client_as(user=member).post(f"{URL}/reservations/999/cancel").status_code == 404


def test_subscriptions_with_area_payment_and_dates(client_as, db_session, member, monkeypatch):
    court = make_facility(db_session, name="Tenis Kortu 1")
    fake_subscriptions(
        monkeypatch,
        member,
        SubscriptionSummary(
            subscription_id=1,
            subscription_type=SubscriptionType.PAKET,
            facility_id=None,
            starts_on=date(2026, 12, 4),
            ends_on=date(2027, 1, 3),
            grace_days=5,
            package_hours=8,
            remaining_hours=3,
            renewal_requested_at=NOW,
        ),
        SubscriptionSummary(
            subscription_id=2,
            subscription_type=SubscriptionType.SABIT_SAAT,
            facility_id=court.facility_id,
            starts_on=date(2027, 1, 1),
            ends_on=date(2027, 1, 31),
            grace_days=5,
            fixed_weekday=1,
            fixed_start_time=time(21),
        ),
        makeup=1,
    )
    paid = {1: PaymentStatus.ODEME_BEKLENIYOR, 2: PaymentStatus.ODENDI}
    monkeypatch.setattr(subscriptions, "get_payment_status", lambda _s, number: paid[number])
    money = {number: make_subscription(db_session).subscription_id for number in paid}
    real = subscriptions.get_member_money(db_session, money.values())
    monkeypatch.setattr(
        subscriptions, "get_member_money", lambda _s, ids: {i: real[money[i]] for i in ids}
    )

    with frozen_time(NOW):
        body = client_as(user=member).get(f"{URL}/subscriptions").json()

    package, fixed = body["subscriptions"]
    assert body["makeup_hours"] == 1
    assert (package["package_hours"], package["remaining_hours"]) == (8, 3)
    assert (package["days_left"], package["grace_ends_on"]) == (-2, "2027-01-08")
    assert (package["payment_status"], package["renewal_requested"]) == ("ODEME_BEKLENIYOR", True)
    assert (fixed["facility_name"], fixed["fixed_weekday"]) == ("Tenis Kortu 1", 1)
    assert (fixed["fixed_start_time"], fixed["days_left"]) == ("21:00:00", 26)
    assert (fixed["payment_status"], fixed["renewal_requested"]) == ("ODENDI", False)


def test_the_current_subscription_comes_before_the_next_period(
    client_as, db_session, member, monkeypatch
):
    own = make_subscription(
        db_session, member, starts_on=date(2026, 12, 16), ends_on=date(2027, 1, 14)
    )

    def unlimited(number: int, starts_on: date, ends_on: date) -> SubscriptionSummary:
        return SubscriptionSummary(
            subscription_id=number,
            subscription_type=SubscriptionType.SINIRSIZ,
            facility_id=None,
            starts_on=starts_on,
            ends_on=ends_on,
            grace_days=5,
        )

    fake_subscriptions(
        monkeypatch,
        member,
        unlimited(2, date(2027, 1, 7), date(2027, 1, 10)),  # ends first, but has not started
        unlimited(1, date(2026, 12, 16), date(2027, 1, 14)),
    )
    monkeypatch.setattr(
        subscriptions, "get_payment_status", lambda _s, _id: PaymentStatus.ODEME_BEKLENIYOR
    )

    real = subscriptions.get_member_money(db_session, [own.subscription_id])[own.subscription_id]
    monkeypatch.setattr(subscriptions, "get_member_money", lambda _s, ids: dict.fromkeys(ids, real))

    with frozen_time(NOW):
        current, ahead = client_as(user=member).get(f"{URL}/subscriptions").json()["subscriptions"]

    assert (current["subscription_id"], current["has_started"]) == (1, True)
    assert (ahead["subscription_id"], ahead["has_started"]) == (2, False)
    period = current["next_period"]
    assert (period["starts_on"], period["ends_on"]) == ("2027-01-15", "2027-02-13")
