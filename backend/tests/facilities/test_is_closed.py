"""[P3-Hi3] #132 - facilities.service.is_closed: an active closure overlaps [starts_at, ends_at)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from app.modules.facilities.facilities import service
from tests.factories import make_facility, make_facility_closure

# Closure of a field from 10:00 to 12:00 (naive UTC, as stored).
CLOSED_FROM = datetime(2027, 1, 5, 10, 0)
CLOSED_UNTIL = datetime(2027, 1, 5, 12, 0)


@pytest.fixture
def field(db_session: Session):
    facility = make_facility(db_session)
    make_facility_closure(
        db_session, facility, starts_at=CLOSED_FROM, ends_at=CLOSED_UNTIL, reason="Zemin onarımı"
    )
    return facility


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2027, 1, 5, hour, minute)


@pytest.mark.parametrize(
    ("starts", "ends"),
    [
        (at(10), at(11)),  # inside, same start
        (at(11), at(12)),  # inside, same end
        (at(10, 30), at(11, 30)),  # fully inside
        (at(9), at(11)),  # starts before, ends inside
        (at(11), at(13)),  # starts inside, ends after
        (at(9), at(13)),  # covers the whole closure
        (at(11, 59), at(13)),  # one minute of overlap at the end
        (at(9), at(10, 1)),  # one minute of overlap at the start
    ],
)
def test_overlapping_ranges_are_closed(db_session: Session, field, starts, ends):
    assert service.is_closed(db_session, field.facility_id, starts, ends) is True


@pytest.mark.parametrize(
    ("starts", "ends"),
    [
        (at(8), at(10)),  # ends exactly when the closure starts
        (at(12), at(13)),  # starts exactly when the closure ends
        (at(7), at(9)),  # well before
        (at(14), at(15)),  # well after
    ],
)
def test_touching_or_separate_ranges_are_open(db_session: Session, field, starts, ends):
    """Half-open ranges: a closure until 12:00 does not block a 12:00 start."""
    assert service.is_closed(db_session, field.facility_id, starts, ends) is False


def test_passive_closure_does_not_count(db_session: Session):
    facility = make_facility(db_session)
    make_facility_closure(
        db_session, facility, starts_at=CLOSED_FROM, ends_at=CLOSED_UNTIL, is_active=False
    )

    assert service.is_closed(db_session, facility.facility_id, at(10), at(11)) is False


def test_closure_of_another_facility_does_not_count(db_session: Session, field):
    other = make_facility(db_session)

    assert service.is_closed(db_session, other.facility_id, at(10), at(11)) is False


def test_any_of_several_closures_counts(db_session: Session, field):
    make_facility_closure(
        db_session,
        field,
        starts_at=at(18),
        ends_at=at(20),
        reason="Aydınlatma bakımı",
    )

    assert service.is_closed(db_session, field.facility_id, at(19), at(21)) is True
    assert service.is_closed(db_session, field.facility_id, at(13), at(17)) is False


def test_multi_day_closure(db_session: Session):
    facility = make_facility(db_session)
    make_facility_closure(
        db_session,
        facility,
        starts_at=datetime(2027, 1, 5, 20),
        ends_at=datetime(2027, 1, 7, 8),
    )

    assert service.is_closed(db_session, facility.facility_id, at(23), at(23) + timedelta(hours=1))
    assert service.is_closed(
        db_session, facility.facility_id, datetime(2027, 1, 6, 12), datetime(2027, 1, 6, 13)
    )
    assert not service.is_closed(
        db_session, facility.facility_id, datetime(2027, 1, 7, 8), datetime(2027, 1, 7, 9)
    )


def test_aware_datetimes_are_compared_in_utc(db_session: Session, field):
    istanbul = timezone(timedelta(hours=3))
    # 13:30 in Istanbul = 10:30 UTC -> inside the closure; 15:00 Istanbul = 12:00 UTC -> open.
    inside = datetime(2027, 1, 5, 13, 30, tzinfo=istanbul)
    touching = datetime(2027, 1, 5, 15, 0, tzinfo=istanbul)

    assert service.is_closed(db_session, field.facility_id, inside, inside + timedelta(hours=1))
    assert not service.is_closed(
        db_session, field.facility_id, touching, touching + timedelta(hours=1)
    )
    assert service.is_closed(
        db_session,
        field.facility_id,
        datetime(2027, 1, 5, 11, tzinfo=UTC),
        datetime(2027, 1, 5, 12, tzinfo=UTC),
    )


def test_empty_range_overlaps_nothing(db_session: Session, field):
    assert service.is_closed(db_session, field.facility_id, at(11), at(11)) is False
    assert service.is_closed(db_session, field.facility_id, at(11, 30), at(10, 30)) is False


def test_unknown_facility_has_no_closure(db_session: Session):
    assert service.is_closed(db_session, 999_999, at(10), at(11)) is False
