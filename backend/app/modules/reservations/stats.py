"""Reservations — dashboard counts (P3-K5). Read-only; only the read layer calls them.

`None` = not built yet: the dashboard shows "Veri hazırlanıyor" instead of a made-up number. The
owner of each issue fills the function and changes its return type to `int`.
"""

from datetime import UTC, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import local_timezone, today_local, utc_now
from app.modules.reservations import repository
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.reservations.slots import day_range


def count_today(session: Session) -> int:
    """Reservations that start today (Europe/Istanbul), without IPTAL and ERTELENDI."""
    today = today_local()
    return repository.count_starting(
        session,
        *day_range(today, today),
        without=repository.NOT_HELD,
    )


def count_pending_equipment_requests(session: Session) -> int:
    """Equipment requests that wait for Depo: BEKLIYOR, or assigned with a note not seen yet."""
    return repository.count_waiting_requests(session, utc_now())


def count_postponed(session: Session) -> int:
    """ERTELENDI reservations whose original start is today (Europe/Istanbul) or later.

    P3-Hi3 (#132). `starts_at` keeps the original start (naive UTC), so "today or later" means at
    or after today's midnight in Europe/Istanbul, converted to UTC. 0 when there is none.
    """
    local_midnight = datetime.combine(today_local(), time.min, tzinfo=local_timezone())
    since = local_midnight.astimezone(UTC).replace(tzinfo=None)
    return (
        session.scalar(
            select(func.count())
            .select_from(Reservation)
            .where(
                Reservation.status == ReservationStatus.ERTELENDI,
                Reservation.starts_at >= since,
            )
        )
        or 0
    )
