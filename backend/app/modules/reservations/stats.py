"""Reservations — dashboard counts (P3-K5). Read-only; only the read layer calls them.

`None` = not built yet: the dashboard shows "Veri hazırlanıyor" instead of a made-up number. The
owner of each issue fills the function and changes its return type to `int`.
"""

from sqlalchemy.orm import Session


def count_today(session: Session) -> int | None:
    """Reservations that start today (Europe/Istanbul), without IPTAL and ERTELENDI."""
    # STUB: P3-H1 (#121)
    return None


def count_pending_equipment_requests(session: Session) -> int | None:
    """Equipment requests that wait for Depo (BEKLIYOR)."""
    # STUB: P3-H3 (#123)
    return None


def count_postponed(session: Session) -> int | None:
    """ERTELENDI reservations whose original start is today (Europe/Istanbul) or later."""
    # STUB: P3-Hi3 (#132)
    return None
