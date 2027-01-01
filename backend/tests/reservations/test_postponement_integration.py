"""[P3-Hi3] #132 - closure -> postponement with the REAL reservation services (P3-H1, #121 merged).

Unlike test_postponement.py, nothing of the reservations module is replaced here:
`postpone_reservations` and `is_slot_free` are Hussam's real implementations. Only
subscriptions.grant_credit is still a stub (P3-L1, #125, not merged), so it is recorded to count
the make-up rights; its effect on the member's balance is NOT tested yet.
"""

from datetime import datetime, time

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName
from app.modules.facilities.facilities.models import AreaType
from app.modules.notifications.models import Notification
from app.modules.reservations import postponement
from app.modules.reservations.models import (
    EquipmentRequestStatus,
    Reservation,
    ReservationStatus,
)
from app.modules.subscriptions import service as subscriptions
from tests.factories import (
    make_facility,
    make_member,
    make_reservation,
    make_reservation_equipment_request,
    make_user,
)

DAY = datetime(2027, 1, 12)


def at(hour: int) -> datetime:
    return DAY.replace(hour=hour)


@pytest.fixture
def credits(monkeypatch) -> list[tuple[int, int | None]]:
    given: list[tuple[int, int | None]] = []
    monkeypatch.setattr(
        subscriptions,
        "grant_credit",
        lambda session, member_user_id, movement_type, *, hours=1, reservation_id=None, note=None: (
            given.append((member_user_id, reservation_id))
        ),
    )
    return given


def book(session, facility, member, hour: int, **extra) -> Reservation:
    return make_reservation(
        session, facility, member, starts_at=at(hour), ends_at=at(hour + 1), **extra
    )


def test_real_flow_postpones_audits_cancels_equipment_and_notifies_once(
    db_session: Session, credits
):
    teknik = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    court = make_facility(db_session, name="Kort 1", area_type=AreaType.TENIS)
    member = make_member(db_session)
    first = book(db_session, court, member, 10)
    second = book(db_session, court, member, 11)
    outside = book(db_session, court, member, 12)
    request = make_reservation_equipment_request(db_session, first)

    result = postponement.close_area(db_session, teknik, court.facility_id, at(10), at(12), "Su")

    assert result.postponed_reservation_ids == (first.reservation_id, second.reservation_id)
    for row in (first, second):
        db_session.refresh(row)
        assert row.status == ReservationStatus.ERTELENDI
        assert row.status_reason == "Alan kapatıldı: Su"
    db_session.refresh(outside)
    assert outside.status == ReservationStatus.AKTIF
    db_session.refresh(request)
    assert request.status == EquipmentRequestStatus.IPTAL
    audited = set(
        db_session.scalars(
            select(AuditLog.entity_id).where(AuditLog.action == "RESERVATION_POSTPONED")
        )
    )
    assert {first.reservation_id, second.reservation_id} <= audited
    assert credits == [(member.user_id, first.reservation_id)]
    notes = db_session.scalars(select(Notification).where(Notification.user_id == member.user_id))
    assert len(notes.all()) == 1


def test_real_slot_check_excludes_an_occupied_alternative(db_session: Session, credits):
    teknik = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    court = make_facility(db_session, name="Kort A", area_type=AreaType.TENIS)
    make_facility(db_session, name="Kort B", area_type=AreaType.TENIS)
    occupied = make_facility(db_session, name="Kort C", area_type=AreaType.TENIS)
    book(db_session, occupied, make_member(db_session), 10)
    member = make_member(db_session)
    book(db_session, court, member, 10)

    postponement.close_area(db_session, teknik, court.facility_id, at(10), at(11), "Zemin")

    [note] = db_session.scalars(
        select(Notification).where(Notification.user_id == member.user_id)
    ).all()
    assert note.message.endswith("Aynı saatte boş alan: Kort B.")


def test_real_flow_repeated_closure_gives_no_second_right(db_session: Session, credits):
    teknik = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    court = make_facility(db_session)
    book(db_session, court, make_member(db_session), 10)

    postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Birinci")
    again = postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "İkinci")

    assert again.postponed_reservation_ids == ()
    assert len(credits) == 1


def test_a_postponed_slot_can_be_booked_again_after_the_closure(db_session: Session, credits):
    """ERTELENDI frees the slot (unique index on AKTIF only); the closure blocks only its range."""
    from app.modules.facilities.facilities import service as facilities
    from app.modules.reservations import service as reservations

    teknik = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    court = make_facility(db_session)
    book(db_session, court, make_member(db_session), 10)

    postponement.close_area(db_session, teknik, court.facility_id, at(10), at(11), "Bakım")

    assert reservations.is_slot_free(db_session, court.facility_id, at(10), at(11)) is True
    assert facilities.is_closed(db_session, court.facility_id, at(10), at(11)) is True
    assert facilities.is_closed(db_session, court.facility_id, at(11), at(12)) is False


def test_an_area_outside_its_working_hours_is_not_suggested(db_session: Session):
    """#132: "Alternatif öneri yalnızca gerçekten boş alanları içerir." An area that is closed for
    the day at that hour cannot be booked then (P3-H1 working hours), so it is no alternative."""
    closed = make_facility(db_session, name="Kort 1", area_type=AreaType.TENIS)
    make_facility(
        db_session,
        name="Kort 2 (öğlene kadar)",
        area_type=AreaType.TENIS,
        opens_at=time(8),
        closes_at=time(12),
    )
    make_facility(db_session, name="Kort 3", area_type=AreaType.TENIS)

    # 12:00 UTC = 15:00 Istanbul: Kort 2 is closed then, Kort 3 is open.
    names = postponement.alternative_area_names(db_session, closed, at(12), at(13))
    # 06:00 UTC = 09:00 Istanbul: both are open.
    morning = postponement.alternative_area_names(db_session, closed, at(6), at(7))

    assert [name for name in names if name.startswith("Kort")] == ["Kort 3"]
    assert [name for name in morning if name.startswith("Kort")] == [
        "Kort 2 (öğlene kadar)",
        "Kort 3",
    ]
