"""#120: the reservation part of the demo data (app/demo/reservations.py). Owner: Hussam."""

from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import User
from app.core.time import frozen_time
from app.demo import __main__ as demo
from app.demo import reservations as part
from app.modules.access.models import AccessDirection, AccessLog, AccessResult
from app.modules.assignments.models import Assignment, AssignmentStatus
from app.modules.inventory.models import StockMovement
from app.modules.reservations import equipment
from app.modules.reservations.models import (
    EquipmentRequestStatus,
    Reservation,
    ReservationEquipmentRequest,
    ReservationStatus,
)

PASSWORD = "Demo-Parola-2026"


# 00:30, 12:00 and 23:30 in Istanbul: the data must load at any hour of the day.
@pytest.mark.parametrize("utc_hour, utc_minute", [(21, 30), (9, 0), (20, 30)])
def test_every_state_is_in_the_data(db_session: Session, utc_hour: int, utc_minute: int):
    with frozen_time(datetime(2027, 1, 4, utc_hour, utc_minute, tzinfo=UTC)):
        demo.run(db_session, PASSWORD)

    states = Counter(db_session.scalars(select(Reservation.status)))
    assert states[ReservationStatus.GELMEDI] == 1
    assert states[ReservationStatus.TAMAMLANDI] >= 3
    assert states[ReservationStatus.AKTIF] >= 4
    assert states.total() == len(part.BOOKINGS)
    requests = Counter(db_session.scalars(select(ReservationEquipmentRequest.status)))
    assert requests == {EquipmentRequestStatus.ATANDI: 4, EquipmentRequestStatus.BEKLIYOR: 1}
    logs = Counter(db_session.execute(select(AccessLog.direction, AccessLog.result)).tuples())
    assert logs == {
        (AccessDirection.GIRIS, AccessResult.KABUL): 2,
        (AccessDirection.CIKIS, AccessResult.KABUL): 2,
    }
    assert len(equipment.list_limits(db_session)) == len(part.LIMITS)


def test_the_past_rackets_came_back_and_no_member_is_overdue(db_session: Session):
    demo.run(db_session, PASSWORD)
    members = select(User.person_id).where(User.email.in_(email for _, email, _ in part.MEMBERS))
    states = Counter(
        db_session.scalars(select(Assignment.status).where(Assignment.person_id.in_(members)))
    )

    assert states == {AssignmentStatus.KAPANDI: 1, AssignmentStatus.ACIK: 3}


def test_a_run_on_a_later_day_adds_nothing(db_session: Session):
    def counts() -> list[int | None]:
        tables = (User, Reservation, ReservationEquipmentRequest, AccessLog, StockMovement)
        return [db_session.scalar(select(func.count()).select_from(t)) for t in tables]

    demo.run(db_session, PASSWORD)
    first = counts()
    with frozen_time(datetime.now(UTC) + timedelta(days=1)):
        demo.run(db_session, PASSWORD)

    assert counts() == first
