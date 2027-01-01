"""Reservations — dashboard counts (P3-K5). Read-only; only the read layer calls them.

`None` = not built yet: the dashboard shows "Veri hazırlanıyor" instead of a made-up number. The
owner of each issue fills the function and changes its return type to `int`.
"""

from sqlalchemy.orm import Session

from app.core.time import today_local
from app.modules.reservations import repository
from app.modules.reservations.models import ReservationStatus
from app.modules.reservations.slots import day_range


def count_today(session: Session) -> int:
    """Reservations that start today (Europe/Istanbul), without IPTAL and ERTELENDI."""
    today = today_local()
    return repository.count_starting(
        session,
        *day_range(today, today),
        without=(ReservationStatus.IPTAL, ReservationStatus.ERTELENDI),
    )


def count_pending_equipment_requests(session: Session) -> int | None:
    """Equipment requests that wait for Depo (BEKLIYOR)."""
    # STUB: P3-H3 (#123)
    return None


def count_postponed(session: Session) -> int | None:
    """ERTELENDI reservations whose original start is today (Europe/Istanbul) or later."""
    # STUB: P3-Hi3 (#132)
    return None
