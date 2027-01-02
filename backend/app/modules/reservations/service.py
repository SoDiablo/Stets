"""Reservations — service layer. Owner: Hussam (P3-H1–H4). Other modules import only this file.

Booking locks the area first and then the member, so a closure of the area (P3-Hi3) and the
member's credit (P3-L1) cannot change in between. The unique index on (facility_id,
active_starts_at) is the final guard against a double booking.
"""

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import (
    MYSQL_DUPLICATE_KEY,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationFailedError,
)
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, paginate
from app.core.time import format_datetime, to_iso_utc, today_local, utc_now
from app.modules.assignments import service as assignments
from app.modules.facilities.facilities import service as facilities
from app.modules.inventory import service as inventory
from app.modules.notifications import service as notifications
from app.modules.reservations import equipment, repository
from app.modules.reservations.models import (  # re-export
    EquipmentRequestStatus as EquipmentRequestStatus,
)
from app.modules.reservations.models import Reservation
from app.modules.reservations.models import ReservationStatus as ReservationStatus
from app.modules.reservations.schemas import (
    BOOKABLE_AREA_TYPES as BOOKABLE_AREA_TYPES,  # re-export
)
from app.modules.reservations.schemas import (
    BookableArea,
    DaySlots,
    MemberBookingInfo,
    MemberSubscriptionInfo,
    RequestedEquipment,
    ReservationCreate,
    ReservationCreated,
    ReservationOut,
    SlotOut,
    SlotState,
    SlotTable,
)
from app.modules.reservations.slots import (
    BOOKING_WINDOW_DAYS,
    SLOT_LENGTH,
    day_range,
    day_slots,
    is_working_slot,
)
from app.modules.reservations.slots import Slot as Slot
from app.modules.subscriptions import service as subscriptions

# Cancelling is free (the hour is given back) while more than this is left (P3-H2).
FREE_CANCEL_BEFORE = timedelta(hours=6)

ENTITY = "reservation"
TABLE_DAYS = 7

NOT_BOOKABLE = "Bu alan için randevu alınamaz."
AREA_NOT_OPEN = "Bu alan şu anda kullanıma açık değil."
NOT_WORKING_HOUR = "Randevu, alanın çalışma saatleri içinde ve saat başında başlamalıdır."
PAST_SLOT = "Geçmiş bir saate randevu alınamaz."
TOO_FAR = f"En fazla {BOOKING_WINDOW_DAYS} gün sonrasına randevu alınabilir."
SLOT_TAKEN = "Bu saat dolu."
SLOTS_TAKEN = "Seçilen saatlerin bazıları dolu."
SLOT_CLOSED = "Alan bu saatte kapalı."
NO_CREDIT = "Kullanılabilir saat hakkı kalmadı. Randevu oluşturulmadı."
MEMBER_REQUIRED = "Randevunun sahibi olan üyeyi seçin."
MEMBER_NOT_FOUND = "Üye hesabı bulunamadı."
MEMBER_INACTIVE = "Pasif üye hesabına randevu oluşturulamaz."
RESERVATION_NOT_FOUND = "Randevu bulunamadı."
NOT_ACTIVE = "Yalnızca aktif bir randevu iptal edilebilir."
ALREADY_STARTED = "Başlamış bir randevu iptal edilemez."
CANCELLED_BY_MEMBER = "Üye tarafından iptal edildi."
CANCELLED_BY_STAFF = "Tesis personeli tarafından iptal edildi."
OWN_ONLY = "Yalnızca kendi adınıza randevu alabilirsiniz."


# --- Booking (P3-H1) ------------------------------------------------------------------------------


def _is_bookable_type(area) -> bool:
    return area.area_type in BOOKABLE_AREA_TYPES and area.parent_facility_id is None


def list_bookable_areas(session: Session) -> list[BookableArea]:
    return [
        BookableArea.model_validate(area)
        for area in facilities.list_available(session)
        if _is_bookable_type(area)
    ]


def _open_area(session: Session, facility_id: int, *, for_update: bool = False):
    """The area if it can be booked now; 404 when unknown, 409 when it is no court or not open."""
    area = facilities.get_facility(session, facility_id, for_update=for_update)
    if not _is_bookable_type(area):
        raise ConflictError(NOT_BOOKABLE)
    if area.status != facilities.FacilityStatus.ACIK:
        raise ConflictError(AREA_NOT_OPEN)
    return area


def slot_table(session: Session, facility_id: int, start: date | None) -> SlotTable:
    """Free and taken hours for up to TABLE_DAYS days from `start` (today when empty)."""
    area = _open_area(session, facility_id)
    today = today_local()
    last_day = today + timedelta(days=BOOKING_WINDOW_DAYS)
    first = start or today
    if first < today:
        raise ValidationFailedError({"start": PAST_SLOT})
    if first > last_day:
        raise ValidationFailedError({"start": TOO_FAR})
    last = min(first + timedelta(days=TABLE_DAYS - 1), last_day)

    days = {
        first + timedelta(days=n): day_slots(
            first + timedelta(days=n), area.opens_at, area.closes_at
        )
        for n in range((last - first).days + 1)
    }
    taken = set(
        find_conflicts(session, facility_id, [slot for slots in days.values() for slot in slots])
    )
    # Ask for the whole week first: an area is rarely closed, and then one query is enough.
    any_closure = facilities.is_closed(session, facility_id, *day_range(first, last))
    now = utc_now()

    def state(slot: Slot) -> SlotState:
        if slot[0] <= now:
            return SlotState.GECMIS
        if slot in taken:
            return SlotState.DOLU
        if any_closure and facilities.is_closed(session, facility_id, *slot):
            return SlotState.KAPALI
        return SlotState.BOS

    return SlotTable(
        facility_id=facility_id,
        last_day=last_day,
        days=[
            DaySlots(
                day=day,
                slots=[SlotOut(starts_at=s[0], ends_at=s[1], state=state(s)) for s in slots],
            )
            for day, slots in days.items()
        ],
    )


def _booking_member_id(actor: User, data: ReservationCreate) -> int:
    if actor.role.role_name == RoleName.UYE:
        if data.member_user_id not in (None, actor.user_id):
            raise ForbiddenError(OWN_ONLY)
        return actor.user_id
    if data.member_user_id is None:
        raise ValidationFailedError({"member_user_id": MEMBER_REQUIRED})
    return data.member_user_id


def _locked_member(session: Session, member_user_id: int) -> User:
    member = repository.get_user(session, member_user_id, for_update=True)
    if member is None or member.role.role_name != RoleName.UYE:
        raise ValidationFailedError({"member_user_id": MEMBER_NOT_FOUND})
    if not member.is_active:
        raise ValidationFailedError({"member_user_id": MEMBER_INACTIVE})
    return member


def member_booking_info(session: Session, member_user_id: int) -> MemberBookingInfo:
    """The member card of the staff booking form; only reads, the rules stay in the booking."""
    member = repository.get_user(session, member_user_id)
    if member is None or member.role.role_name != RoleName.UYE:
        raise NotFoundError(MEMBER_NOT_FOUND)
    history = assignments.get_person_assignments(session, member.person_id)
    person = history["person"]
    return MemberBookingInfo(
        user_id=member.user_id,
        full_name=member.full_name,
        email=member.email,
        phone=person.phone,
        is_active=member.is_active,
        # The status, not the date: the same test as the BR-09 check of a booking.
        has_overdue_assignment=any(
            item["status"] == assignments.AssignmentStatus.GECIKMIS
            for item in history["assignments"]
        ),
        has_open_assignment_exception=person.has_open_assignment_exception,
        subscriptions=[
            MemberSubscriptionInfo.model_validate(item)
            for item in subscriptions.get_active_for_user(session, member_user_id)
        ],
        makeup_hours=subscriptions.get_makeup_hours(session, member_user_id),
    )


def create_reservation(
    session: Session, actor: User, data: ReservationCreate
) -> ReservationCreated:
    """Book one hour (one transaction): reservation, credit, equipment, audit log, notification."""
    member_user_id = _booking_member_id(actor, data)
    starts_at = data.starts_at.astimezone(UTC).replace(tzinfo=None)
    slot = (starts_at, starts_at + SLOT_LENGTH)
    if starts_at <= utc_now():
        raise ValidationFailedError({"starts_at": PAST_SLOT})
    if starts_at >= day_range(today_local(), today_local() + timedelta(BOOKING_WINDOW_DAYS))[1]:
        raise ValidationFailedError({"starts_at": TOO_FAR})

    # Ends the read snapshot taken by the login check; after the area lock below, every read sees
    # what other bookings and closures have committed.
    session.commit()
    for_member = actor.user_id != member_user_id
    with session.begin_nested():  # a refused credit takes the reservation back as well
        area, member, (reservation,) = _add_reservations(
            session,
            member_user_id=member_user_id,
            facility_id=data.facility_id,
            slots=[slot],
            created_by=actor.user_id,
            subscription_id=None,
            source="staff" if for_member else "member",
        )
        if not subscriptions.consume_credit(session, member.user_id, reservation.reservation_id):
            raise ConflictError(NO_CREDIT)
        requests = equipment.add_requests(
            session, actor, area, member, reservation, data.equipment, data.equipment_note
        )
        if for_member:
            notifications.notify_user(
                session,
                member.user_id,
                "Randevunuz oluşturuldu",
                f"{area.name} alanı için {format_datetime(starts_at)} randevunuz oluşturuldu.",
                entity_type=ENTITY,
                entity_id=reservation.reservation_id,
            )
    session.commit()
    return ReservationCreated(
        reservation_id=reservation.reservation_id,
        facility_name=area.name,
        starts_at=slot[0],
        ends_at=slot[1],
        equipment=[
            RequestedEquipment(equipment_id=row.equipment_id, status=row.status) for row in requests
        ],
    )


def _add_reservations(
    session: Session,
    *,
    member_user_id: int,
    facility_id: int,
    slots: Sequence[Slot],
    created_by: int,
    subscription_id: int | None,
    source: str,
):
    """The rules every booking shares; returns (area, member, reservations). Never commits."""
    area = _open_area(session, facility_id, for_update=True)
    # Before the insert: its foreign key takes a shared lock on the member, and two bookings of
    # one member would then deadlock when both ask for the full lock in consume_credit.
    member = _locked_member(session, member_user_id)
    now = utc_now()
    for slot in slots:
        when = format_datetime(slot[0])
        if slot[0] <= now:
            raise ValidationFailedError({"starts_at": PAST_SLOT}, f"{when}: {PAST_SLOT}")
        if not is_working_slot(slot, area.opens_at, area.closes_at):
            raise ValidationFailedError(
                {"starts_at": NOT_WORKING_HOUR}, f"{when}: {NOT_WORKING_HOUR}"
            )
    if taken := find_conflicts(session, facility_id, slots):
        raise _taken_error(taken, slots)
    for slot in slots:
        if facilities.is_closed(session, facility_id, *slot):
            raise ConflictError(f"{format_datetime(slot[0])}: {SLOT_CLOSED}")

    rows = [
        Reservation(
            facility_id=facility_id,
            member_user_id=member_user_id,
            created_by=created_by,
            subscription_id=subscription_id,
            starts_at=starts_at,
            ends_at=ends_at,
            status=ReservationStatus.AKTIF,
            created_at=now,
        )
        for starts_at, ends_at in slots
    ]
    try:
        with session.begin_nested():  # a refused booking must not use up the BR-09 exception
            assignments.use_booking_right(session, member.person_id)
            repository.add_all(session, rows)
    except IntegrityError as error:
        if error.orig is None or error.orig.args[0] != MYSQL_DUPLICATE_KEY:
            raise
        taken = _conflicts(session, facility_id, slots, locking=True)
        raise _taken_error(taken, slots) from None
    for row in rows:
        _audit(
            session,
            created_by,
            AuditAction.RESERVATION_CREATED,
            row,
            {"facility": area.name, "member": member.full_name, "source": source},
        )
    return area, member, rows


def _taken_error(taken: Sequence[Slot], slots: Sequence[Slot]) -> ConflictError:
    return ConflictError(
        SLOT_TAKEN if len(slots) == 1 else SLOTS_TAKEN,
        details={
            "taken_slots": [
                {"starts_at": to_iso_utc(starts_at), "ends_at": to_iso_utc(ends_at)}
                for starts_at, ends_at in taken
            ]
        },
    )


def _audit(
    session: Session, user_id: int | None, action: AuditAction, row: Reservation, details: dict
) -> None:
    audit.log(
        session,
        user_id,
        action,
        ENTITY,
        row.reservation_id,
        {**details, "starts_at": to_iso_utc(row.starts_at)},
    )


def _facility_names(session: Session, facility_ids: Iterable[int]) -> dict[int, str]:
    return {fid: facilities.get_facility(session, fid).name for fid in set(facility_ids)}


def list_reservations(
    session: Session,
    params: PageParams,
    *,
    day: date | None = None,
    and_later: bool = False,
    facility_id: int | None = None,
    status: ReservationStatus | None = None,
    valid_only: bool = False,
) -> Page[ReservationOut]:
    """Staff list, earliest first. `and_later`: from `day` on; `valid_only`: NOT_HELD left out."""
    starts_from, starts_before = day_range(day, day) if day else (None, None)
    if and_later:
        starts_before = None
    page = paginate(
        session,
        repository.reservations_query(
            facility_id=facility_id,
            starts_from=starts_from,
            starts_before=starts_before,
            status=status,
            without=repository.NOT_HELD if valid_only else (),
        ),
        params,
    )
    names = _facility_names(session, (row.facility_id for row, _, _ in page.items))
    now = utc_now()
    return Page[ReservationOut](
        items=[
            ReservationOut(
                reservation_id=row.reservation_id,
                facility_id=row.facility_id,
                facility_name=names[row.facility_id],
                member_user_id=row.member_user_id,
                member_name=member_name,
                created_by_name=created_by_name,
                starts_at=row.starts_at,
                ends_at=row.ends_at,
                status=row.status,
                status_reason=row.status_reason,
                is_fixed_hour=row.subscription_id is not None,
                can_cancel=row.status == ReservationStatus.AKTIF and row.starts_at > now,
            )
            for row, member_name, created_by_name in page.items
        ],
        total=page.total,
        page=page.page,
        page_size=page.page_size,
    )


# --- Interfaces for other modules -----------------------------------------------------------------


def is_slot_free(
    session: Session, facility_id: int, starts_at: datetime, ends_at: datetime
) -> bool:
    """True if the area has no AKTIF reservation overlapping [starts_at, ends_at) (UTC).

    The final guard is the unique index on (facility_id, active_starts_at); this is the check
    that gives the user a clear message first.
    """
    return not find_conflicts(session, facility_id, [(starts_at, ends_at)])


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
    rows = repository.for_member(session, member_user_id)
    names = _facility_names(session, (row.facility_id for row in rows))
    requests: dict[int, list[EquipmentRequestSummary]] = {}
    for request in repository.requests_of(session, [row.reservation_id for row in rows]):
        requests.setdefault(request.reservation_id, []).append(
            EquipmentRequestSummary(
                equipment_name=inventory.get_equipment(session, request.equipment_id).name,
                requested_qty=request.requested_qty,
                approved_qty=request.approved_qty,
                status=request.status,
            )
        )
    return [
        ReservationSummary(
            reservation_id=row.reservation_id,
            facility_id=row.facility_id,
            facility_name=names[row.facility_id],
            starts_at=row.starts_at,
            ends_at=row.ends_at,
            status=row.status,
            status_reason=row.status_reason,
            equipment=tuple(requests.get(row.reservation_id, ())),
        )
        for row in rows
    ]


def cancel(session: Session, actor: User, reservation_id: int) -> bool:
    """Cancel an AKTIF reservation that has not started; True if the used hour is given back.

    A member may cancel only their own (another member's is 404), Yönetici and Teknik Personel any.
    Only an hour that was really used for it goes back: when staff cancel, or when more than
    FREE_CANCEL_BEFORE is left.
    Owns the transaction: status, credit, equipment, notification and audit log, one commit.
    ConflictError when it is not AKTIF any more or has already started.
    """
    by_member = actor.role.role_name == RoleName.UYE
    found = repository.get_reservation(session, reservation_id)
    if found is None or (by_member and found.member_user_id != actor.user_id):
        raise NotFoundError(RESERVATION_NOT_FOUND)
    # Member first, then the reservation: the order a booking takes its locks in.
    repository.get_user(session, found.member_user_id, for_update=True)
    row = repository.get_reservation(session, reservation_id, for_update=True)
    now = utc_now()
    if row.status != ReservationStatus.AKTIF:
        raise ConflictError(NOT_ACTIVE)
    if row.starts_at <= now:
        raise ConflictError(ALREADY_STARTED)

    used = subscriptions.used_credit_for_reservation(session, reservation_id)
    refund = used is not None and (not by_member or row.starts_at - now > FREE_CANCEL_BEFORE)
    _close(
        session,
        [row],
        ReservationStatus.IPTAL,
        AuditAction.RESERVATION_CANCELLED,
        CANCELLED_BY_MEMBER if by_member else CANCELLED_BY_STAFF,
        user_id=actor.user_id,
    )
    if refund:
        subscriptions.grant_credit(
            session,
            row.member_user_id,
            # A package hour goes back to its package as IADE; PAKET would be a new package.
            used
            if used == subscriptions.CreditMovementType.TELAFI
            else subscriptions.CreditMovementType.IADE,
            reservation_id=row.reservation_id,
        )
    if not by_member:
        area_name = facilities.get_facility(session, row.facility_id).name
        notifications.notify_user(
            session,
            row.member_user_id,
            "Randevunuz iptal edildi",
            f"{area_name} alanındaki {format_datetime(row.starts_at)} randevunuz tesis personeli "
            "tarafından iptal edildi.",
            entity_type=ENTITY,
            entity_id=row.reservation_id,
        )
    session.commit()
    return refund


# --- For fixed_slots.py (P3-L1, Lina), postponement.py (P3-Hi3, Hilana) and the reports (P3-L5) ---
# The three write functions run in the caller's transaction: they flush but never commit, so the
# caller saves its own changes together with the reservations, or nothing at all. They write the
# audit log; credits and notifications are the caller's job.


def find_conflicts(session: Session, facility_id: int, slots: Sequence[Slot]) -> list[Slot]:
    """The slots that are taken, i.e. not `is_slot_free`, in the order given; [] if all are free.

    Reservations only: closures are checked with `facilities.is_closed`.
    """
    return _conflicts(session, facility_id, slots)


def _conflicts(
    session: Session, facility_id: int, slots: Sequence[Slot], *, locking: bool = False
) -> list[Slot]:
    if not slots:
        return []
    booked = repository.active_overlapping(
        session,
        facility_id,
        min(slot[0] for slot in slots),
        max(slot[1] for slot in slots),
        for_update=locking,
    )
    return [
        slot for slot in slots if any(r.starts_at < slot[1] and r.ends_at > slot[0] for r in booked)
    ]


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
    apply (working hours, closures, not in the past), but not the BOOKING_WINDOW_DAYS limit.
    The member needs a phone, and an overdue one an exception (BusinessRuleError BR-09, P3-H2);
    the whole series uses up that one exception.

    ConflictError when a slot is taken, also when a simultaneous booking wins the unique index.
    It lists every taken slot, in ISO 8601 UTC:
    details={"taken_slots": [{"starts_at": "2027-01-05T18:00:00Z", "ends_at": "..."}]}
    """
    if len(set(slots)) != len(slots):
        raise ValueError("slots must not contain the same slot twice")
    _area, _member, rows = _add_reservations(
        session,
        member_user_id=member_user_id,
        facility_id=facility_id,
        slots=slots,
        created_by=created_by,
        subscription_id=subscription_id,
        source=source,
    )
    return [row.reservation_id for row in rows]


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
    cancelled too, and equipment of a reservation that has not started returns to stock.
    For a member's own cancellation use `cancel`.
    """
    if (subscription_id is None) == (reservation_ids is None):
        raise ValueError("give exactly one of subscription_id and reservation_ids")
    rows = repository.active_not_started_for_update(
        session, utc_now(), subscription_id=subscription_id, reservation_ids=reservation_ids
    )
    _close(session, rows, ReservationStatus.IPTAL, AuditAction.RESERVATION_CANCELLED, reason)
    return len(rows)


def _close(
    session: Session,
    rows: Sequence[Reservation],
    status: ReservationStatus,
    action: AuditAction,
    reason: str,
    user_id: int | None = None,
) -> None:
    """New status with a reason, equipment requests cancelled, one audit row each. No commit.

    `user_id` is None when the system does it (the published interfaces pass no user).
    """
    now = utc_now()
    for row in rows:
        row.status = status
        row.status_reason = reason
        row.status_changed_at = now
        row.status_changed_by = user_id
    session.flush()
    if rows:
        equipment.cancel_requests(session, rows, user_id, reason)
    names = _facility_names(session, (row.facility_id for row in rows))
    for row in rows:
        _audit(
            session, user_id, action, row, {"facility": names[row.facility_id], "reason": reason}
        )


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
    cancelled too, and equipment of a reservation that has not started returns to stock.
    """
    rows = repository.active_overlapping(session, facility_id, starts_at, ends_at, for_update=True)
    _close(session, rows, ReservationStatus.ERTELENDI, AuditAction.RESERVATION_POSTPONED, reason)
    return [PostponedReservation(row.reservation_id, row.member_user_id) for row in rows]


class EndedReservation(NamedTuple):
    reservation_id: int
    member_user_id: int
    facility_id: int
    starts_at: datetime


def finish_ended(session: Session, attended: Callable[[EndedReservation], bool]) -> int:
    """AKTIF reservations whose end has passed: TAMAMLANDI if `attended`, else GELMEDI (P3-H4).

    Called by the job of the access module, which knows who entered. Requests still waiting for
    Depo are closed; equipment that was given stays on the member until it is returned. No commit.
    """
    now = utc_now()
    rows = repository.ended_active_for_update(session, now)
    for row in rows:
        came = attended(
            EndedReservation(row.reservation_id, row.member_user_id, row.facility_id, row.starts_at)
        )
        row.status = ReservationStatus.TAMAMLANDI if came else ReservationStatus.GELMEDI
        row.status_changed_at = now
    session.flush()
    if rows:
        repository.cancel_waiting_requests(session, [row.reservation_id for row in rows])
    return len(rows)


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
    rows = session.execute(
        repository.reservations_query(
            facility_id=filters.facility_id,
            starts_from=day_range(filters.date_from, filters.date_from)[0]
            if filters.date_from
            else None,
            starts_before=day_range(filters.date_to, filters.date_to)[1]
            if filters.date_to
            else None,
            status=filters.status,
        )
    ).all()
    names = _facility_names(session, (row.facility_id for row, _, _ in rows))
    return [
        ReservationReportRow(
            reservation_id=row.reservation_id,
            facility_name=names[row.facility_id],
            member_name=member_name,
            starts_at=row.starts_at,
            ends_at=row.ends_at,
            status=row.status,
        )
        for row, member_name, _ in rows
    ]


def reservation_names(session: Session, reservation_ids: Collection[int]) -> dict[int, str]:
    """`Tenis Kortu, 05.01.2027 18:00` for each id: the history of a subscription (#175)."""
    rows = repository.by_ids(session, reservation_ids)
    names = _facility_names(session, (row.facility_id for row in rows))
    return {
        row.reservation_id: f"{names[row.facility_id]}, {format_datetime(row.starts_at)}"
        for row in rows
    }
