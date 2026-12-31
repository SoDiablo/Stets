"""Reservations — service layer. Owner: Hussam (P3-H1–H4). Other modules import only this file."""

from datetime import datetime

from sqlalchemy.orm import Session


def is_slot_free(
    session: Session, facility_id: int, starts_at: datetime, ends_at: datetime
) -> bool:
    """True if the area has no AKTIF reservation overlapping [starts_at, ends_at) (UTC).

    The final guard is the unique index on (facility_id, active_starts_at); this is the check
    that gives the user a clear message first.
    """
    # STUB: P3-H1 (#121)
    return True
