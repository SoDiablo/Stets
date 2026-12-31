"""Reservations — service layer. Owner: Hussam (P3-H1–H4). Other modules import only this file."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.modules.reservations.models import ReservationStatus as ReservationStatus  # re-export


def is_slot_free(
    session: Session, facility_id: int, starts_at: datetime, ends_at: datetime
) -> bool:
    """True if the area has no AKTIF reservation overlapping [starts_at, ends_at) (UTC).

    The final guard is the unique index on (facility_id, active_starts_at); this is the check
    that gives the user a clear message first.
    """
    # STUB: P3-H1 (#121)
    return True


@dataclass(frozen=True)
class ReservationSummary:
    """One reservation as other modules see it. Times are naive UTC, as stored."""

    reservation_id: int
    facility_id: int
    facility_name: str
    starts_at: datetime
    ends_at: datetime
    status: ReservationStatus


def list_for_user(session: Session, member_user_id: int) -> list[ReservationSummary]:
    """Every reservation of the member (any status), earliest first.

    Used by the staff access QR (P3-K4) and the member's own screens (P3-K2).
    """
    # STUB: P3-H1 (#121)
    return []
