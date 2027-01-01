"""[P3-Hi3] #132 - reservations.stats.count_postponed (dashboard "Ertelenen Randevular", P3-K5).

Definition (Kusai, #132): ERTELENDI reservations whose original start is today (Europe/Istanbul)
or later. 0 when there is none.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.time import frozen_time
from app.modules.reservations import stats
from app.modules.reservations.models import ReservationStatus
from tests.factories import make_facility, make_reservation

# "Now" = 5 January 2027, 10:00 UTC = 13:00 in Istanbul (UTC+3).
# Today's midnight in Istanbul = 4 January 2027, 21:00 UTC.
NOW = datetime(2027, 1, 5, 10, 0, tzinfo=UTC)
ISTANBUL_MIDNIGHT_UTC = datetime(2027, 1, 4, 21, 0)


def postponed(session: Session, facility, starts_at: datetime):
    return make_reservation(
        session,
        facility,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(hours=1),
        status=ReservationStatus.ERTELENDI,
    )


def test_no_reservations_is_zero(db_session: Session):
    with frozen_time(NOW):
        assert stats.count_postponed(db_session) == 0


def test_counts_postponed_from_today_in_istanbul(db_session: Session):
    field = make_facility(db_session)
    postponed(db_session, field, ISTANBUL_MIDNIGHT_UTC)  # 00:00 today Istanbul: counted
    postponed(db_session, field, datetime(2027, 1, 5, 7))  # earlier today: counted
    postponed(db_session, field, datetime(2027, 1, 9, 17))  # later: counted
    postponed(db_session, field, ISTANBUL_MIDNIGHT_UTC - timedelta(minutes=1))  # 23:59 yesterday

    with frozen_time(NOW):
        assert stats.count_postponed(db_session) == 3


def test_only_the_postponed_status_counts(db_session: Session):
    field = make_facility(db_session)
    start = datetime(2027, 1, 6, 15)
    for offset, status in enumerate(
        (
            ReservationStatus.AKTIF,
            ReservationStatus.IPTAL,
            ReservationStatus.TAMAMLANDI,
            ReservationStatus.GELMEDI,
        )
    ):
        make_reservation(
            db_session,
            field,
            starts_at=start + timedelta(hours=offset),
            ends_at=start + timedelta(hours=offset + 1),
            status=status,
        )
    postponed(db_session, field, start + timedelta(days=1))

    with frozen_time(NOW):
        assert stats.count_postponed(db_session) == 1


def test_counts_across_facilities(db_session: Session):
    postponed(db_session, make_facility(db_session), datetime(2027, 1, 6, 15))
    postponed(db_session, make_facility(db_session), datetime(2027, 1, 6, 15))

    with frozen_time(NOW):
        assert stats.count_postponed(db_session) == 2


def test_the_day_boundary_follows_istanbul_not_utc(db_session: Session):
    """At 22:30 UTC on 4 January it is already 5 January 01:30 in Istanbul, so a postponed
    reservation that started at 21:30 UTC (00:30 Istanbul, 5 January) is "today"."""
    field = make_facility(db_session)
    postponed(db_session, field, datetime(2027, 1, 4, 21, 30))

    with frozen_time(datetime(2027, 1, 4, 22, 30, tzinfo=UTC)):
        assert stats.count_postponed(db_session) == 1
    with frozen_time(datetime(2027, 1, 5, 21, 30, tzinfo=UTC)):  # 6 January 00:30 Istanbul
        assert stats.count_postponed(db_session) == 0


def test_dashboard_gets_a_number_not_none(db_session: Session):
    with frozen_time(NOW):
        assert isinstance(stats.count_postponed(db_session), int)
