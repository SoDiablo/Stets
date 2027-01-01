"""[P3-Hi4] #133 - after a Büyük changing-room fault: notify, or close the sport area (Kusai).

Real services end to end through POST /faults: facilities, reservations (postpone_reservations,
is_slot_free), notifications and the audit log. Only subscriptions.grant_credit is still a stub
(P3-L1, #125), so it is recorded to count the make-up rights.

The clock is frozen at 13:00 Istanbul (10:00 UTC) on 12.01.2027; "today" ends at 21:00 UTC.
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import RoleName
from app.core.time import frozen_time
from app.modules.facilities.facilities.models import (
    AreaType,
    Facility,
    FacilityClosure,
    FacilityStatus,
)
from app.modules.facilities.faults.models import FaultReport
from app.modules.notifications.models import Notification
from app.modules.reservations import room_faults
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.subscriptions import service as subscriptions
from tests.clients import ApiClient
from tests.factories import make_facility, make_member, make_reservation, make_user

URL = "/api/v1/faults"
NOW = datetime(2027, 1, 12, 10, 0)  # 13:00 Istanbul
END_OF_TODAY = datetime(2027, 1, 12, 21, 0)  # 00:00 Istanbul on 13.01


@pytest.fixture(autouse=True)
def clock():
    with frozen_time(NOW):
        yield


@pytest.fixture
def credits(monkeypatch) -> list[int]:
    given: list[int] = []
    monkeypatch.setattr(
        subscriptions,
        "grant_credit",
        lambda session, member_user_id, movement_type, **_: given.append(member_user_id),
    )
    return given


@pytest.fixture
def pool(db_session: Session) -> Facility:
    return make_facility(db_session, name="Havuz", area_type=AreaType.YUZME_HAVUZU)


def room(session: Session, parent: Facility, name: str, **extra) -> Facility:
    return make_facility(
        session,
        name=name,
        area_type=AreaType.SOYUNMA_ODASI,
        parent_facility_id=parent.facility_id,
        **extra,
    )


def book(session: Session, area: Facility, member, start: datetime) -> Reservation:
    return make_reservation(
        session, area, member, starts_at=start, ends_at=start + timedelta(hours=1)
    )


def report(client: ApiClient, facility_id: int, degree: str = "BUYUK"):
    response = client.post(
        URL,
        json={
            "facility_id": facility_id,
            "description": "Su bastı",
            "severity": "YUKSEK",
            "room_fault_degree": degree,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def notes(session: Session, user_id: int, title: str | None = None) -> list[Notification]:
    statement = select(Notification).where(Notification.user_id == user_id)
    if title is not None:
        statement = statement.where(Notification.title == title)
    return list(session.scalars(statement))


def closures(session: Session, facility_id: int) -> list[FacilityClosure]:
    return list(
        session.scalars(select(FacilityClosure).where(FacilityClosure.facility_id == facility_id))
    )


def status(session: Session, row: Reservation) -> ReservationStatus:
    session.refresh(row)
    return row.status


# --- An open alternative room: notify, postpone nothing -----------------------------------------


def test_alternative_room_notifies_staff_and_todays_members_once(
    client_as, db_session: Session, pool, credits
):
    yonetici = make_user(db_session, RoleName.YONETICI)
    teknik = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    depo = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    passive = make_user(db_session, RoleName.YONETICI, is_active=False)
    faulty = room(db_session, pool, "Soyunma A")
    room(db_session, pool, "Soyunma B")
    two_today, one_today, tomorrow, earlier = (make_member(db_session) for _ in range(4))
    first = book(db_session, pool, two_today, datetime(2027, 1, 12, 12))
    second = book(db_session, pool, two_today, datetime(2027, 1, 12, 15))
    book(db_session, pool, one_today, datetime(2027, 1, 12, 20))
    next_day = book(db_session, pool, tomorrow, datetime(2027, 1, 12, 22))  # 01:00 on 13.01
    book(db_session, pool, earlier, datetime(2027, 1, 12, 7))  # ended before now
    other_area = make_facility(db_session, area_type=AreaType.TENIS)
    book(db_session, other_area, make_member(db_session), datetime(2027, 1, 12, 12))

    answer = report(client_as(user=teknik), faulty.facility_id)

    assert [r["name"] for r in answer["alternative_rooms"]] == ["Soyunma B"]
    assert answer["postponed_count"] is None
    db_session.refresh(faulty)
    assert faulty.status == FacilityStatus.ARIZALI
    # Nothing postponed, no closure, no make-up right.
    assert {status(db_session, r) for r in (first, second, next_day)} == {ReservationStatus.AKTIF}
    assert closures(db_session, pool.facility_id) == []
    assert credits == []
    # One notification per person: staff (the reporter too) and members with a reservation today.
    title = room_faults.TITLE
    for user in (yonetici, teknik, two_today, one_today):
        assert len(notes(db_session, user.user_id, title)) == 1, user.full_name
    for user in (depo, passive, tomorrow, earlier):
        assert notes(db_session, user.user_id, title) == []
    [member_note] = notes(db_session, two_today.user_id, title)
    assert "Soyunma B" in member_note.message
    assert "Bugünkü randevunuz devam ediyor" in member_note.message
    assert (member_note.entity_type, member_note.entity_id) == ("reservation", first.reservation_id)
    [staff_note] = notes(db_session, yonetici.user_id, title)
    assert "Kullanılabilecek soyunma odaları: Soyunma B." in staff_note.message
    assert staff_note.entity_type == "fault_report"
    assert staff_note.entity_id == answer["fault_id"]


def test_alternative_room_with_no_reservation_today_notifies_only_staff(
    teknik_client: ApiClient, db_session: Session, pool
):
    yonetici = make_user(db_session, RoleName.YONETICI)
    member = make_member(db_session)
    book(db_session, pool, member, datetime(2027, 1, 13, 9))
    faulty = room(db_session, pool, "Soyunma A")
    room(db_session, pool, "Soyunma B")

    report(teknik_client, faulty.facility_id)

    assert len(notes(db_session, yonetici.user_id, room_faults.TITLE)) == 1
    assert notes(db_session, member.user_id) == []


# --- No open alternative: close the sport area until the end of today ---------------------------


def test_no_alternative_closes_the_sport_area_until_midnight_and_postpones(
    client_as, db_session: Session, pool, credits
):
    yonetici = make_user(db_session, RoleName.YONETICI)
    teknik = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    faulty = room(db_session, pool, "Soyunma A")
    room(db_session, pool, "Soyunma B (bakımda)", status=FacilityStatus.BAKIMDA)
    make_facility(db_session, area_type=AreaType.DUS, parent_facility_id=pool.facility_id)
    member, other = make_member(db_session), make_member(db_session)
    rows = [
        book(db_session, pool, member, datetime(2027, 1, 12, 11)),
        book(db_session, pool, member, datetime(2027, 1, 12, 16)),
        book(db_session, pool, other, datetime(2027, 1, 12, 20)),
    ]
    next_day = book(db_session, pool, other, datetime(2027, 1, 12, 21))  # 00:00 on 13.01

    answer = report(client_as(user=teknik), faulty.facility_id)

    assert answer["alternative_rooms"] == []
    assert answer["postponed_count"] == 3
    [closure] = closures(db_session, pool.facility_id)
    assert (closure.starts_at, closure.ends_at) == (NOW, END_OF_TODAY)
    assert closure.fault_id == answer["fault_id"]
    assert closure.reason == "Soyunma odası arızası: Soyunma A"
    assert closure.created_by == teknik.user_id
    assert [status(db_session, r) for r in rows] == [ReservationStatus.ERTELENDI] * 3
    assert status(db_session, next_day) == ReservationStatus.AKTIF
    # The #132 workflow: one make-up right and one notification per member.
    assert sorted(credits) == sorted([member.user_id, other.user_id])
    assert len(notes(db_session, member.user_id)) == 1
    assert len(notes(db_session, other.user_id)) == 1
    assert notes(db_session, yonetici.user_id, room_faults.TITLE) == []
    db_session.refresh(faulty)
    assert faulty.status == FacilityStatus.ARIZALI


def test_no_alternative_and_no_reservation_still_closes_the_area(
    teknik_client: ApiClient, db_session: Session, pool, credits
):
    faulty = room(db_session, pool, "Soyunma A")

    answer = report(teknik_client, faulty.facility_id)

    assert answer["postponed_count"] == 0
    assert len(closures(db_session, pool.facility_id)) == 1
    assert credits == []


# --- Unchanged and retry-safe ---------------------------------------------------------------


def test_small_fault_changes_nothing(teknik_client: ApiClient, db_session: Session, pool, credits):
    yonetici = make_user(db_session, RoleName.YONETICI)
    member = make_member(db_session)
    booked = book(db_session, pool, member, datetime(2027, 1, 12, 12))
    faulty = room(db_session, pool, "Soyunma A")

    answer = report(teknik_client, faulty.facility_id, "KUCUK")

    assert answer["postponed_count"] is None
    assert status(db_session, booked) == ReservationStatus.AKTIF
    assert closures(db_session, pool.facility_id) == []
    assert notes(db_session, yonetici.user_id) == notes(db_session, member.user_id) == []


def test_a_repeated_big_fault_on_a_closed_room_does_nothing_again(
    teknik_client: ApiClient, db_session: Session, pool, credits
):
    member = make_member(db_session)
    book(db_session, pool, member, datetime(2027, 1, 12, 12))
    faulty = room(db_session, pool, "Soyunma A")
    report(teknik_client, faulty.facility_id)

    again = report(teknik_client, faulty.facility_id)

    assert again["postponed_count"] is None
    assert len(closures(db_session, pool.facility_id)) == 1
    assert credits == [member.user_id]
    assert len(notes(db_session, member.user_id)) == 1


def test_second_room_closing_later_postpones_once_the_first_was_notified(
    teknik_client: ApiClient, db_session: Session, pool, credits
):
    member = make_member(db_session)
    booked = book(db_session, pool, member, datetime(2027, 1, 12, 12))
    first, second = room(db_session, pool, "Soyunma A"), room(db_session, pool, "Soyunma B")

    assert report(teknik_client, first.facility_id)["postponed_count"] is None
    assert report(teknik_client, second.facility_id)["postponed_count"] == 1

    assert status(db_session, booked) == ReservationStatus.ERTELENDI
    # Told once that room B is open, then once that the reservation is postponed.
    titles = sorted(note.title for note in notes(db_session, member.user_id))
    assert titles == sorted([room_faults.TITLE, "Randevunuz ertelendi"])


def test_a_failure_saves_nothing(teknik_client: ApiClient, db_session: Session, pool, monkeypatch):
    member = make_member(db_session)
    booked = book(db_session, pool, member, datetime(2027, 1, 12, 12))
    faulty = room(db_session, pool, "Soyunma A")
    db_session.commit()

    def fail(*args, **kwargs):
        raise RuntimeError("kredi servisi hata verdi")

    monkeypatch.setattr(subscriptions, "grant_credit", fail)
    # The test client re-raises server errors (the real app answers 500 INTERNAL_ERROR).
    with pytest.raises(RuntimeError):
        teknik_client.post(
            URL,
            json={
                "facility_id": faulty.facility_id,
                "description": "Su bastı",
                "severity": "YUKSEK",
                "room_fault_degree": "BUYUK",
            },
        )

    db_session.rollback()
    assert status(db_session, booked) == ReservationStatus.AKTIF
    db_session.refresh(faulty)
    assert faulty.status == FacilityStatus.ACIK
    assert closures(db_session, pool.facility_id) == []
    assert (
        db_session.scalars(
            select(FaultReport).where(FaultReport.facility_id == faulty.facility_id)
        ).all()
        == []
    )
    assert notes(db_session, member.user_id) == []


def test_the_detail_answer_has_no_postponed_count(
    teknik_client: ApiClient, db_session: Session, pool, credits
):
    faulty = room(db_session, pool, "Soyunma A")
    fault_id = report(teknik_client, faulty.facility_id)["fault_id"]

    assert teknik_client.get(f"{URL}/{fault_id}").json()["postponed_count"] is None
