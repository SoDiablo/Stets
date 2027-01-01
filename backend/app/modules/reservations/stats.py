"""Reservations — dashboard counts (P3-K5). Read-only; only the read layer calls them.

`None` = not built yet: the dashboard shows "Veri hazırlanıyor" instead of a made-up number. The
owner of each issue fills the function and changes its return type to `int`.
"""

from datetime import UTC, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import local_timezone, today_local
from app.modules.reservations.models import Reservation, ReservationStatus


def count_today(session: Session) -> int | None:
    """Reservations that start today (Europe/Istanbul), without IPTAL and ERTELENDI."""
    # STUB: P3-H1 (#121)
    return None


def count_pending_equipment_requests(session: Session) -> int | None:
    """Equipment requests that wait for Depo (BEKLIYOR)."""
    # STUB: P3-H3 (#123)
    return None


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
