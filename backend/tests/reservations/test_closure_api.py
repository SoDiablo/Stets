"""[P3-Hi3] #132 - POST/GET /api/v1/reservations/closures (contract approved by Kusai).

Real MySQL and the real reservation services (P3-H1). Only subscriptions.grant_credit is still a
stub (P3-L1, #125); it is recorded here, so the member's credit balance is NOT verified yet.
"""

from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import RoleName
from app.modules.facilities.facilities.models import FacilityClosure
from app.modules.notifications.models import Notification
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.subscriptions import service as subscriptions
from tests.clients import ApiClient
from tests.factories import (
    make_facility,
    make_facility_closure,
    make_member,
    make_reservation,
    make_user,
)

URL = "/api/v1/reservations/closures"
DAY = datetime(2027, 1, 12)


def at(hour: int) -> datetime:
    return DAY.replace(hour=hour)


def iso(hour: int) -> str:
    return f"2027-01-12T{hour:02d}:00:00Z"


def body(facility_id: int, start: int = 9, end: int = 12, reason: str = "Zemin onarımı") -> dict:
    return {
        "facility_id": facility_id,
        "starts_at": iso(start),
        "ends_at": iso(end),
        "reason": reason,
    }


@pytest.fixture
def credits(monkeypatch) -> list[int]:
    given: list[int] = []
    monkeypatch.setattr(
        subscriptions,
        "grant_credit",
        lambda session, member_user_id, movement_type, *, hours=1, reservation_id=None, note=None: (
            given.append(member_user_id)
        ),
    )
    return given


def book(session, facility, member, hour: int) -> Reservation:
    return make_reservation(session, facility, member, starts_at=at(hour), ends_at=at(hour + 1))


def fields(response) -> dict:
    assert response.status_code == 400, response.text
    return response.json()["error"]["details"]["fields"]


# --- POST ------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_staff_create_a_closure_and_reservations_are_postponed(
    client_as, db_session: Session, credits, role
):
    staff = client_as(role)
    court = make_facility(db_session)
    member = make_member(db_session)
    a, b = book(db_session, court, member, 9), book(db_session, court, member, 10)
    other = book(db_session, court, make_member(db_session), 11)
    outside = book(db_session, court, member, 12)

    response = staff.post(URL, json=body(court.facility_id))

    assert response.status_code == 201, response.text
    data = response.json()
    # 3 reservations of 2 members: the count is reservations, not members.
    assert data["postponed_count"] == 3
    closure = db_session.get(FacilityClosure, data["closure_id"])
    assert (closure.facility_id, closure.starts_at, closure.ends_at) == (
        court.facility_id,
        at(9),
        at(12),
    )
    assert (closure.reason, closure.created_by) == ("Zemin onarımı", staff.user.user_id)
    for row in (a, b, other):
        db_session.refresh(row)
        assert row.status == ReservationStatus.ERTELENDI
    db_session.refresh(outside)
    assert outside.status == ReservationStatus.AKTIF
    assert sorted(credits) == sorted({member.user_id, other.member_user_id})


def test_local_time_with_offset_is_stored_as_utc(yonetici_client: ApiClient, db_session, credits):
    court = make_facility(db_session)

    response = yonetici_client.post(
        URL,
        json={
            "facility_id": court.facility_id,
            "starts_at": "2027-01-12T12:00:00+03:00",
            "ends_at": "2027-01-12T15:00:00+03:00",
            "reason": "Bakım",
        },
    )

    closure = db_session.get(FacilityClosure, response.json()["closure_id"])
    assert (closure.starts_at, closure.ends_at) == (at(9), at(12))


def test_no_reservation_in_range_gives_zero(yonetici_client: ApiClient, db_session, credits):
    court = make_facility(db_session)

    response = yonetici_client.post(URL, json=body(court.facility_id))

    assert response.status_code == 201
    assert response.json()["postponed_count"] == 0


@pytest.mark.parametrize(
    ("start", "end"),
    [(12, 9), (10, 10)],
    ids=["end-before-start", "equal"],
)
def test_invalid_range_is_rejected(yonetici_client: ApiClient, db_session, credits, start, end):
    court = make_facility(db_session)
    booked = book(db_session, court, make_member(db_session), 10)

    response = yonetici_client.post(URL, json=body(court.facility_id, start, end))

    assert fields(response)["ends_at"] == "Kapanış bitişi başlangıcından sonra olmalıdır."
    db_session.refresh(booked)
    assert booked.status == ReservationStatus.AKTIF
    assert (
        db_session.scalars(
            select(FacilityClosure).where(FacilityClosure.facility_id == court.facility_id)
        ).all()
        == []
    )


@pytest.mark.parametrize("reason", ["", "   "])
def test_blank_reason_is_rejected(yonetici_client: ApiClient, db_session, credits, reason):
    court = make_facility(db_session)

    assert (
        fields(yonetici_client.post(URL, json=body(court.facility_id, reason=reason)))["reason"]
        == "Kapanış için gerekçe yazın."
    )


def test_missing_reason_and_long_reason_are_rejected(
    yonetici_client: ApiClient, db_session, credits
):
    court = make_facility(db_session)
    missing = body(court.facility_id)
    del missing["reason"]

    assert fields(yonetici_client.post(URL, json=missing))["reason"] == "Bu alan zorunludur."
    assert "reason" in fields(
        yonetici_client.post(URL, json=body(court.facility_id, reason="x" * 501))
    )
    ok = yonetici_client.post(URL, json=body(court.facility_id, reason="x" * 500))
    assert ok.status_code == 201


def test_time_without_zone_and_bad_facility_id_are_rejected(yonetici_client: ApiClient, credits):
    no_zone = {**body(1), "starts_at": "2027-01-12T09:00:00"}

    assert "starts_at" in fields(yonetici_client.post(URL, json=no_zone))
    assert "facility_id" in fields(yonetici_client.post(URL, json={**body(1), "facility_id": 0}))


def test_unknown_facility_is_404(yonetici_client: ApiClient, credits):
    response = yonetici_client.post(URL, json=body(999_999))

    assert response.status_code == 404


def test_depo_and_member_cannot_create(client_as, db_session: Session, credits):
    court = make_facility(db_session)
    depo = client_as(RoleName.DEPO_SORUMLUSU)
    member = client_as(user=make_member(db_session))

    assert depo.post(URL, json=body(court.facility_id)).status_code == 403
    assert member.post(URL, json=body(court.facility_id)).status_code == 403
    assert (
        db_session.scalars(
            select(FacilityClosure).where(FacilityClosure.facility_id == court.facility_id)
        ).all()
        == []
    )


def test_anonymous_is_401(client: ApiClient):
    assert client.post(URL, json=body(1)).status_code == 401
    assert client.get(URL, params={"facility_id": 1}).status_code == 401


def test_a_failure_saves_nothing(yonetici_client: ApiClient, db_session, monkeypatch):
    """Single transaction: if the make-up right fails, no closure, postponement or notification."""
    court = make_facility(db_session)
    member = make_member(db_session)
    booked = book(db_session, court, member, 10)
    db_session.commit()

    def fail(*args, **kwargs):
        raise RuntimeError("kredi servisi hata verdi")

    monkeypatch.setattr(subscriptions, "grant_credit", fail)
    # The test client re-raises server errors (the real app answers 500 INTERNAL_ERROR).
    with pytest.raises(RuntimeError):
        yonetici_client.post(URL, json=body(court.facility_id))

    db_session.rollback()
    db_session.refresh(booked)
    assert booked.status == ReservationStatus.AKTIF
    assert (
        db_session.scalars(
            select(FacilityClosure).where(FacilityClosure.facility_id == court.facility_id)
        ).all()
        == []
    )
    assert (
        db_session.scalars(select(Notification).where(Notification.user_id == member.user_id)).all()
        == []
    )


# --- GET -------------------------------------------------------------------------------------


def test_list_returns_only_this_facility_newest_first_with_creator(
    teknik_client: ApiClient, db_session: Session
):
    court, other = make_facility(db_session), make_facility(db_session)
    creator = make_user(db_session, RoleName.TEKNIK_PERSONEL, full_name="Zeynep Arslan")
    older = make_facility_closure(
        db_session, court, starts_at=at(8), ends_at=at(9), reason="Boya", created_by=creator.user_id
    )
    newer = make_facility_closure(
        db_session,
        court,
        starts_at=at(18),
        ends_at=at(20),
        reason="Işık",
        created_by=creator.user_id,
    )
    make_facility_closure(db_session, other, starts_at=at(10), ends_at=at(11))

    response = teknik_client.get(URL, params={"facility_id": court.facility_id})

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == 2
    assert [item["closure_id"] for item in data["items"]] == [newer.closure_id, older.closure_id]
    first = data["items"][0]
    assert first == {
        "closure_id": newer.closure_id,
        "starts_at": "2027-01-12T18:00:00Z",
        "ends_at": "2027-01-12T20:00:00Z",
        "reason": "Işık",
        "created_by_name": "Zeynep Arslan",
    }


def test_list_is_for_yonetici_too(yonetici_client: ApiClient, db_session: Session):
    court = make_facility(db_session)

    response = yonetici_client.get(URL, params={"facility_id": court.facility_id})

    assert response.status_code == 200
    assert response.json()["items"] == []


def test_list_needs_a_known_facility(yonetici_client: ApiClient):
    assert yonetici_client.get(URL).status_code == 400
    assert yonetici_client.get(URL, params={"facility_id": 999_999}).status_code == 404


def test_depo_and_member_cannot_list(client_as, db_session: Session):
    court = make_facility(db_session)
    make_facility_closure(db_session, court)

    depo = client_as(RoleName.DEPO_SORUMLUSU)
    member = client_as(user=make_member(db_session))

    assert depo.get(URL, params={"facility_id": court.facility_id}).status_code == 403
    assert member.get(URL, params={"facility_id": court.facility_id}).status_code == 403
