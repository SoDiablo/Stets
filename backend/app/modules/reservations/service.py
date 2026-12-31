"""Reservations — service layer. Owner: Hussam (P3-H1–H4). Other modules import only this file."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.models import User
from app.modules.reservations.models import (  # re-export
    EquipmentRequestStatus as EquipmentRequestStatus,
)
from app.modules.reservations.models import ReservationStatus as ReservationStatus

# Cancelling is free (the hour is given back) while more than this is left (P3-H2).
FREE_CANCEL_BEFORE = timedelta(hours=6)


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
class EquipmentRequestSummary:
    """One equipment pre-request of a reservation (P3-H3)."""

    equipment_name: str
    requested_qty: int
    approved_qty: int | None  # set when Depo changed the quantity
    status: EquipmentRequestStatus


@dataclass(frozen=True)
class ReservationSummary:
    """One reservation as other modules see it. Times are naive UTC, as stored."""

    reservation_id: int
    facility_id: int
    facility_name: str
    starts_at: datetime
    ends_at: datetime
    status: ReservationStatus
    status_reason: str | None = None  # why it was cancelled or postponed; shown to the member
    equipment: tuple[EquipmentRequestSummary, ...] = ()


def list_for_user(session: Session, member_user_id: int) -> list[ReservationSummary]:
    """Every reservation of the member (any status), earliest first.

    Used by the staff access QR (P3-K4) and the member's own screens (P3-K2).
    """
    # STUB: P3-H1 (#121)
    return []


def cancel(session: Session, actor: User, reservation_id: int) -> bool:
    """Cancel an AKTIF reservation that has not started; True if the used hour was given back.

    A member may cancel only their own (another member's is 404), Yönetici and Teknik Personel any.
    Owns the transaction: status, credit (FREE_CANCEL_BEFORE), equipment and audit log, one commit.
    ConflictError when it is not AKTIF any more or has already started.
    """
    # STUB: P3-H2 (#122)
    raise NotFoundError("Randevu bulunamadı.")
