"""[P3-Hi3] #132 - closure -> postponement, make-up right and alternative area.

Reservations, closures and notifications are real rows (MySQL). Three providers are not filled
yet, so the tests replace them with their documented contracts only:
- reservations.postpone_reservations (P3-H1, #121): a fake that does what its docstring says
  (AKTIF rows overlapping the range -> ERTELENDI with the reason), on the real rows;
- subscriptions.grant_credit (P3-L1, #125): recorded, to count the make-up rights given;
- reservations.is_slot_free (P3-H1, #121): controlled, to mark an alternative area as busy.
These tests therefore prove this file's logic, not the end-to-end flow with the real providers.
"""

from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationFailedError
from app.core.models import RoleName
from app.modules.facilities.facilities.models import AreaType, FacilityClosure, FacilityStatus
from app.modules.notifications.models import Notification
from app.modules.reservations import postponement
from app.modules.reservations import service as reservations
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.subscriptions import service as subscriptions
from tests.factories import make_facility, make_member, make_reservation, make_user

DAY = datetime(2027, 1, 12)


def at(hour: int) -> datetime:
    return DAY.replace(hour=hour)


@pytest.fixture(autouse=True)
def postpone_contract(monkeypatch) -> list[dict]:
    """Fake of reservations.postpone_reservations following its docstring; records the calls."""
    calls: list[dict] = []

    def fake(session, *, facility_id, starts_at, ends_at, reason):
        calls.append(
            {
                "facility_id": facility_id,
                "starts_at": starts_at,
                "ends_at": ends_at,
                "reason": reason,
            }
        )
        rows = session.scalars(
            select(Reservation)
            .where(
                Reservation.facility_id == facility_id,
                Reservation.status == ReservationStatus.AKTIF,
                Reservation.starts_at < ends_at,
                Reservation.ends_at > starts_at,
            )
            .order_by(Reservation.starts_at, Reservation.reservation_id)
        ).all()
        for row in rows:
            row.status = ReservationStatus.ERTELENDI
            row.status_reason = reason
        session.flush()
        return [reservations.PostponedReservation(r.reservation_id, r.member_user_id) for r in rows]

    monkeypatch.setattr(reservations, "postpone_reservations", fake)
    return calls


@pytest.fixture
def credits(monkeypatch) -> list[dict]:
    given: list[dict] = []

    def record(session, member_user_id, movement_type, *, hours=1, reservation_id=None, note=None):
        given.append(
            {
                "member": member_user_id,
                "type": movement_type,
                "hours": hours,
                "reservation_id": reservation_id,
            }
        )

    monkeypatch.setattr(subscriptions, "grant_credit", record)
    return given


@pytest.fixture
def busy(monkeypatch) -> set[int]:
    """Facility ids whose slot counts as taken."""
    taken: set[int] = set()
    monkeypatch.setattr(
        reservations,
        "is_slot_free",
        lambda session, facility_id, starts_at, ends_at: facility_id not in taken,
    )
    return taken


@pytest.fixture
def teknik(db_session: Session):
    return make_user(db_session, RoleName.TEKNIK_PERSONEL)


def book(session, facility, member, hour: int, **extra):
    return make_reservation(
        session, facility, member, starts_at=at(hour), ends_at=at(hour + 1), **extra
    )


def notifications_of(session, user_id: int) -> list[Notification]:
    return list(session.scalars(select(Notification).where(Notification.user_id == user_id)))


def test_reservations_inside_are_postponed_outside_untouched(
    db_session: Session, teknik, credits, busy
):
    """Acceptance criterion 1 of #132."""
    court = make_facility(db_session, area_type=AreaType.TENIS)
    member = make_member(db_session)
    before = book(db_session, court, member, 8)  # 08-09, ends when the closure starts
    inside = book(db_session, court, member, 10)  # 10-11
    overlapping = book(db_session, court, make_member(db_session), 11)  # 11-12
    after = book(db_session, court, member, 12)  # 12-13, starts when the closure ends

    result = postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Zemin")

    assert set(result.postponed_reservation_ids) == {
        inside.reservation_id,
        overlapping.reservation_id,
    }
    for reservation in (inside, overlapping):
        db_session.refresh(reservation)
        assert reservation.status == ReservationStatus.ERTELENDI
        assert reservation.status_reason == "Alan kapatıldı: Zemin"
        assert reservation.active_starts_at is None  # the slot is free again
    for reservation in (before, after):
        db_session.refresh(reservation)
        assert reservation.status == ReservationStatus.AKTIF


def test_closure_is_recorded_in_the_same_transaction(db_session: Session, teknik, credits, busy):
    court = make_facility(db_session)

    result = postponement.close_area(
        db_session, teknik, court.facility_id, at(9), at(12), "  Aydınlatma arızası  "
    )

    closure = db_session.get(FacilityClosure, result.closure_id)
    assert (closure.starts_at, closure.ends_at, closure.reason) == (
        at(9),
        at(12),
        "Aydınlatma arızası",
    )
    assert (closure.is_active, closure.created_by) == (True, teknik.user_id)


def test_each_member_gets_one_right_and_one_notification(
    db_session: Session, teknik, credits, busy
):
    """Acceptance criterion 2 of #132: two reservations of one member -> one right, one message."""
    court = make_facility(db_session, name="Kort 1", area_type=AreaType.TENIS)
    first, second = make_member(db_session), make_member(db_session)
    a = book(db_session, court, first, 9)
    book(db_session, court, first, 10)
    c = book(db_session, court, second, 11)

    result = postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Su")

    assert sorted(result.notified_user_ids) == sorted([first.user_id, second.user_id])
    assert sorted((g["member"], g["reservation_id"]) for g in credits) == sorted(
        [(first.user_id, a.reservation_id), (second.user_id, c.reservation_id)]
    )
    assert all(
        g["type"] == subscriptions.CreditMovementType.TELAFI and g["hours"] == 1 for g in credits
    )
    [note_first] = notifications_of(db_session, first.user_id)
    [note_second] = notifications_of(db_session, second.user_id)
    assert note_first.title == "Randevunuz ertelendi"
    assert "2 randevunuz ertelendi" in note_first.message
    assert "1 saat telafi hakkı" in note_first.message
    assert (note_first.entity_type, note_first.entity_id) == ("reservation", a.reservation_id)
    assert "12.01.2027 14:00 randevunuz ertelendi" in note_second.message  # 11:00 UTC


def test_a_second_overlapping_closure_gives_nothing_twice(
    db_session: Session, teknik, credits, busy
):
    court = make_facility(db_session)
    member = make_member(db_session)
    book(db_session, court, member, 10)

    postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Birinci")
    again = postponement.close_area(db_session, teknik, court.facility_id, at(10), at(13), "İkinci")

    assert again.postponed_reservation_ids == ()
    assert len(credits) == 1
    assert len(notifications_of(db_session, member.user_id)) == 1


def test_cancelled_and_finished_reservations_are_not_touched(
    db_session: Session, teknik, credits, busy
):
    court = make_facility(db_session)
    cancelled = book(db_session, court, make_member(db_session), 10, status=ReservationStatus.IPTAL)

    result = postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Bakım")

    assert result.postponed_reservation_ids == ()
    db_session.refresh(cancelled)
    assert cancelled.status == ReservationStatus.IPTAL
    assert credits == []


def test_fixed_slot_reservations_are_postponed_too(db_session: Session, teknik, credits, busy):
    """Reservations of a fixed-hour subscription are ordinary AKTIF rows with subscription_id."""
    from tests.factories import make_subscription

    court = make_facility(db_session)
    member = make_member(db_session)
    subscription = make_subscription(db_session, member, facility_id=court.facility_id)
    fixed = book(db_session, court, member, 10, subscription_id=subscription.subscription_id)

    result = postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Bakım")

    assert result.postponed_reservation_ids == (fixed.reservation_id,)


def test_reservations_of_other_areas_are_not_touched(db_session: Session, teknik, credits, busy):
    court, other = make_facility(db_session), make_facility(db_session)
    elsewhere = book(db_session, other, make_member(db_session), 10)

    postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Bakım")

    db_session.refresh(elsewhere)
    assert elsewhere.status == ReservationStatus.AKTIF


# --- Alternative areas (acceptance criterion 3: only really free areas) -----------------------


def test_alternatives_are_free_open_areas_of_the_same_type(
    db_session: Session, teknik, credits, busy
):
    court = make_facility(db_session, name="Kort A", area_type=AreaType.TENIS)
    free = make_facility(db_session, name="Kort B", area_type=AreaType.TENIS)
    taken = make_facility(db_session, name="Kort C", area_type=AreaType.TENIS)
    closed = make_facility(db_session, name="Kort D", area_type=AreaType.TENIS)
    make_facility(
        db_session, name="Kort E", area_type=AreaType.TENIS, status=FacilityStatus.BAKIMDA
    )
    make_facility(db_session, name="Salon F", area_type=AreaType.BASKETBOL)  # other type
    busy.add(taken.facility_id)
    postponement.close_area(db_session, teknik, closed.facility_id, at(9), at(12), "Kapalı")
    member = make_member(db_session)
    book(db_session, court, member, 10)

    postponement.close_area(db_session, teknik, court.facility_id, at(10), at(11), "Zemin")

    [note] = notifications_of(db_session, member.user_id)
    assert note.message.endswith("Aynı saatte boş alan: Kort B.")
    assert free.name in note.message
    for name in ("Kort A", "Kort C", "Kort D", "Kort E", "Salon F"):
        assert f"{name}," not in note.message and f"{name}." not in note.message


def test_no_alternative_means_no_alternative_sentence(db_session: Session, teknik, credits, busy):
    court = make_facility(db_session, area_type=AreaType.YUZME_HAVUZU)
    member = make_member(db_session)
    book(db_session, court, member, 10)

    postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Klor")

    [note] = notifications_of(db_session, member.user_id)
    assert "boş alan" not in note.message


def test_alternatives_are_checked_per_reservation_time(db_session: Session, teknik, credits, busy):
    court = make_facility(db_session, name="Saha 1", area_type=AreaType.HALI_SAHA)
    spare = make_facility(db_session, name="Saha 2", area_type=AreaType.HALI_SAHA)
    # Saha 2 is closed at 10-11 only.
    postponement.close_area(db_session, teknik, spare.facility_id, at(10), at(11), "Bakım")
    member = make_member(db_session)
    book(db_session, court, member, 10)
    book(db_session, court, member, 11)

    postponement.close_area(db_session, teknik, court.facility_id, at(10), at(12), "Su")

    [note] = notifications_of(db_session, member.user_id)
    assert "12.01.2027 13:00 boş alan" not in note.message  # 10:00 UTC: Saha 2 closed
    assert "12.01.2027 14:00 boş alan: Saha 2." in note.message  # 11:00 UTC: free


# --- Validation and message limits ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("starts", "ends", "reason", "field"),
    [
        (at(12), at(12), "Bakım", "ends_at"),
        (at(12), at(9), "Bakım", "ends_at"),
        (at(9), at(12), "   ", "reason"),
        (at(9), at(12), "x" * 501, "reason"),
    ],
)
def test_invalid_closure_changes_nothing(
    db_session: Session, teknik, credits, busy, starts, ends, reason, field
):
    court = make_facility(db_session)
    booked = book(db_session, court, make_member(db_session), 10)

    with pytest.raises(ValidationFailedError) as error:
        postponement.close_area(db_session, teknik, court.facility_id, starts, ends, reason)

    assert field in error.value.details["fields"]
    db_session.refresh(booked)
    assert booked.status == ReservationStatus.AKTIF
    assert credits == []


def test_unknown_area_is_404(db_session: Session, teknik, credits, busy):
    with pytest.raises(NotFoundError):
        postponement.close_area(db_session, teknik, 999_999, at(9), at(12), "Bakım")


def test_long_names_and_many_reservations_stay_within_the_limit(
    db_session: Session, teknik, credits, busy
):
    court = make_facility(db_session, name="K" * 120, area_type=AreaType.TENIS)
    for index in range(3):
        make_facility(db_session, name=f"{index}" + "Y" * 110, area_type=AreaType.TENIS)
    member = make_member(db_session)
    for hour in range(8, 16):
        book(db_session, court, member, hour)

    postponement.close_area(db_session, teknik, court.facility_id, at(8), at(16), "R" * 500)

    [note] = notifications_of(db_session, member.user_id)
    assert len(note.message) <= 500
    assert note.message.startswith("K" * 59 + "… alanı kapatıldığı için 8 randevunuz ertelendi.")


def test_a_failure_rolls_everything_back(db_session: Session, teknik, busy, monkeypatch):
    court = make_facility(db_session)
    booked = book(db_session, court, make_member(db_session), 10)
    db_session.commit()  # the prepared rows survive the rollback below

    def fail(*args, **kwargs):
        raise RuntimeError("kredi servisi hata verdi")

    monkeypatch.setattr(subscriptions, "grant_credit", fail)
    with pytest.raises(RuntimeError):
        postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Bakım")
    db_session.rollback()

    db_session.refresh(booked)
    assert booked.status == ReservationStatus.AKTIF
    assert (
        db_session.scalars(
            select(FacilityClosure).where(FacilityClosure.facility_id == court.facility_id)
        ).all()
        == []
    )


def test_the_facility_module_does_not_import_reservations():
    """Module boundary (Kusai, #132): the flow starts from the reservations side."""
    import ast
    from pathlib import Path

    source = Path(postponement.__file__).parents[1] / "facilities" / "facilities" / "service.py"
    imported = {
        node.module
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert not any(name.startswith("app.modules.reservations") for name in imported)


def test_uses_the_reservations_contract_with_the_closure_range(
    db_session: Session, teknik, credits, busy, postpone_contract
):
    court = make_facility(db_session)

    postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Su basması")

    assert postpone_contract == [
        {
            "facility_id": court.facility_id,
            "starts_at": at(9),
            "ends_at": at(12),
            "reason": "Alan kapatıldı: Su basması",
        }
    ]


def test_this_file_changes_no_reservation_itself(
    db_session: Session, teknik, credits, busy, monkeypatch
):
    """With the real P3-H1 stub (returns []) nothing is postponed, credited or notified:
    the status change belongs to reservations.service.postpone_reservations."""
    monkeypatch.setattr(reservations, "postpone_reservations", lambda session, **kwargs: [])
    court = make_facility(db_session)
    member = make_member(db_session)
    booked = book(db_session, court, member, 10)

    result = postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Bakım")

    db_session.refresh(booked)
    assert booked.status == ReservationStatus.AKTIF
    assert result.postponed_reservation_ids == ()
    assert credits == [] and notifications_of(db_session, member.user_id) == []
    assert db_session.get(FacilityClosure, result.closure_id) is not None  # the closure is kept


def test_closure_without_reservations_saves_only_the_closure(
    db_session: Session, teknik, credits, busy
):
    court = make_facility(db_session)

    result = postponement.close_area(db_session, teknik, court.facility_id, at(9), at(12), "Bakım")

    assert result.postponed_reservation_ids == () and result.notified_user_ids == ()
    assert credits == []
    assert db_session.get(FacilityClosure, result.closure_id).facility_id == court.facility_id


def test_a_closed_court_is_not_offered_even_when_it_has_no_reservation(
    db_session: Session, teknik, credits, busy
):
    court = make_facility(db_session, name="Kort X", area_type=AreaType.TENIS)
    other = make_facility(db_session, name="Kort Y", area_type=AreaType.TENIS)
    postponement.close_area(db_session, teknik, other.facility_id, at(9), at(12), "Boya")
    member = make_member(db_session)
    book(db_session, court, member, 10)

    postponement.close_area(db_session, teknik, court.facility_id, at(10), at(11), "Zemin")

    [note] = notifications_of(db_session, member.user_id)
    assert "boş alan" not in note.message
