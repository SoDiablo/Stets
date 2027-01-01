"""Reservations — service layer. Owner: Hussam (P3-H1–H4). Other modules import only this file."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import NamedTuple

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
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


# --- For fixed_slots.py (P3-L1, Lina), postponement.py (P3-Hi3, Hilana) and the reports (P3-L5) ---
# The three write functions run in the caller's transaction: they flush but never commit, so the
# caller saves its own changes together with the reservations, or nothing at all. They write the
# audit log; credits and notifications are the caller's job.

Slot = tuple[datetime, datetime]  # (starts_at, ends_at), naive UTC; the end is not included


def find_conflicts(session: Session, facility_id: int, slots: Sequence[Slot]) -> list[Slot]:
    """The slots that are taken, i.e. not `is_slot_free`, in the order given; [] if all are free.

    Reservations only: closures are checked with `facilities.is_closed`.
    """
    # STUB: P3-H1 (#121)
    return []


def create_reservations_bulk(
    session: Session,
    *,
    member_user_id: int,
    facility_id: int,
    slots: Sequence[Slot],
    created_by: int,
    subscription_id: int | None = None,
    source: str,
) -> list[int]:
    """Create one AKTIF reservation per slot, all or none; the new ids in the order of `slots`.

    `created_by` is the user who books. `source` names the flow for the audit log (for example
    "fixed_slots"); the table has no column for it. Uses no credit. The rules of a single booking
    apply (working hours, closures).

    ConflictError when a slot is taken, also when a simultaneous booking wins the unique index.
    It lists every taken slot, in ISO 8601 UTC:
    details={"taken_slots": [{"starts_at": "2027-01-05T18:00:00Z", "ends_at": "..."}]}
    """
    # STUB: P3-H1 (#121) - refuses, so that no caller reports reservations that were not saved.
    raise ConflictError("Toplu randevu oluşturma henüz hazır değil.")


def release_reservations(
    session: Session,
    *,
    subscription_id: int | None = None,
    reservation_ids: Collection[int] | None = None,
    reason: str,
) -> int:
    """Set AKTIF reservations that have not started to IPTAL; how many were changed.

    Give exactly one of `subscription_id` (all of its reservations) and `reservation_ids`
    (ValueError otherwise). Reservations in another status or already started are skipped.
    `reason` becomes `status_reason`, which the member sees. Their equipment requests are
    cancelled too. For a member's own cancellation use `cancel`.
    """
    # STUB: P3-H1 (#121)
    return 0


class PostponedReservation(NamedTuple):
    reservation_id: int
    member_user_id: int


def postpone_reservations(
    session: Session, *, facility_id: int, starts_at: datetime, ends_at: datetime, reason: str
) -> list[PostponedReservation]:
    """Set the area's AKTIF reservations overlapping [starts_at, ends_at) (UTC) to ERTELENDI.

    Fixed-hour reservations included. Returns the changed ones, earliest first; a member with
    several reservations appears once for each. `starts_at` / `ends_at` of the reservations stay,
    `reason` becomes `status_reason`, which the member sees. Their equipment requests are
    cancelled too.
    """
    # STUB: P3-H1 (#121)
    return []


@dataclass(frozen=True)
class ReservationReportFilters:
    """Filters of the Randevular report (P3-L5); None = no filter."""

    facility_id: int | None = None
    date_from: date | None = None  # local day of starts_at, included
    date_to: date | None = None  # local day of starts_at, included
    status: ReservationStatus | None = None


@dataclass(frozen=True)
class ReservationReportRow:
    """One line of the Randevular report. Times are naive UTC, as stored."""

    reservation_id: int
    facility_name: str
    member_name: str
    starts_at: datetime
    ends_at: datetime
    status: ReservationStatus


def list_for_report(
    session: Session, filters: ReservationReportFilters
) -> list[ReservationReportRow]:
    """Every reservation that matches, earliest first. Read-only."""
    # STUB: P3-H1 (#121)
    return []
