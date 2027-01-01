"""Equipment requests of a reservation and their limits (P3-H3). Owner: Hussam.

A request in stock becomes a normal zimmet at once (ATANDI); otherwise it waits for Depo
(BEKLIYOR). Products are read through the inventory service, zimmets are made by the assignments
service. Used by service.py and router.py of this package only.
"""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import (
    BusinessRuleError,
    ConflictError,
    NotFoundError,
    ValidationFailedError,
)
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, paginate
from app.core.time import format_datetime, to_local, utc_now
from app.modules.assignments import service as assignments
from app.modules.facilities.facilities import service as facilities
from app.modules.facilities.facilities.service import AreaType
from app.modules.inventory import service as inventory
from app.modules.notifications import service as notifications
from app.modules.reservations import repository
from app.modules.reservations.models import (
    EquipmentRequestStatus,
    Reservation,
    ReservationEquipmentRequest,
    ReservationStatus,
)
from app.modules.reservations.schemas import (
    EquipmentItem,
    EquipmentLimitIn,
    EquipmentLimitOut,
    EquipmentOption,
    EquipmentRequestOut,
)

ENTITY = "equipment_request"

NOT_OFFERED = "Seçilen ekipman bu alan türü için istenemez."
REQUEST_NOT_FOUND = "Ekipman talebi bulunamadı."
ALREADY_DECIDED = "Bu talep daha önce sonuçlandırılmış."
APPROVE_DEPO_ONLY = (
    "Ekipman talebini yalnızca Depo Sorumlusu onaylayabilir veya adedini değiştirebilir."
)
RESERVATION_OVER = "Randevu aktif olmadığı veya bittiği için talep onaylanamaz."
ALREADY_HANDED_OUT = (
    "Randevu başladığı veya iade işlemi yapıldığı için zimmet buradan değiştirilemez. "
    "Zimmet / İade ekranını kullanın."
)
SERIAL_MAX_ONE = "Seri numaralı ürün için azami adet 1 olmalıdır."
INACTIVE_PRODUCT = "Yalnızca aktif bir ürün için azami adet belirlenebilir."


def _is_active(product) -> bool:
    return product.status == inventory.EquipmentStatus.AKTIF


# --- Limits ---------------------------------------------------------------------------------------


def list_options(session: Session, facility_id: int) -> list[EquipmentOption]:
    """What a booking of this area may ask for. The stock is not shown: members see this."""
    area = facilities.get_facility(session, facility_id)
    found = []
    for limit in repository.equipment_limits(session, area.area_type):
        product = inventory.get_equipment(session, limit.equipment_id)
        if _is_active(product):
            found.append(
                EquipmentOption(
                    equipment_id=product.equipment_id,
                    name=product.name,
                    unit=product.unit,
                    max_qty=limit.max_qty,
                )
            )
    return sorted(found, key=lambda option: option.name)


def _limit_out(session: Session, limit) -> EquipmentLimitOut:
    product = inventory.get_equipment(session, limit.equipment_id)
    return EquipmentLimitOut(
        area_type=limit.area_type,
        equipment_id=limit.equipment_id,
        equipment_name=product.name,
        unit=product.unit,
        max_qty=limit.max_qty,
    )


def list_limits(session: Session) -> list[EquipmentLimitOut]:
    return [_limit_out(session, limit) for limit in repository.equipment_limits(session)]


def set_limit(session: Session, actor: User, data: EquipmentLimitIn) -> EquipmentLimitOut:
    """Add the limit of an area type and product, or change it."""
    product = inventory.get_equipment(session, data.equipment_id)
    if not _is_active(product):
        raise ValidationFailedError({"equipment_id": INACTIVE_PRODUCT})
    if product.track_type == inventory.TrackType.SERINO and data.max_qty > 1:
        raise ValidationFailedError({"max_qty": SERIAL_MAX_ONE})
    old = repository.equipment_limit(session, data.area_type, data.equipment_id)
    old_qty = old.max_qty if old else None
    limit = repository.save_equipment_limit(
        session, data.area_type, data.equipment_id, data.max_qty
    )
    if old_qty != data.max_qty:
        audit.log(
            session,
            actor.user_id,
            AuditAction.EQUIPMENT_LIMIT_CHANGED,
            "area_equipment_limit",
            limit.limit_id,
            {
                "area_type": data.area_type,
                "equipment": product.name,
                "max_qty": {"old": old_qty, "new": data.max_qty},
            },
        )
    session.commit()
    return _limit_out(session, limit)


def _check_limit(
    session: Session, area_type: AreaType, equipment_id: int, quantity: int, field: str
) -> None:
    limit = repository.equipment_limit(session, area_type, equipment_id)
    if limit is None:
        raise ValidationFailedError({field: NOT_OFFERED})
    if quantity > limit.max_qty:
        product = inventory.get_equipment(session, equipment_id)
        raise ValidationFailedError(
            {field: f"{product.name}: en fazla {limit.max_qty} {product.unit} istenebilir."}
        )


# --- Requests of a booking ------------------------------------------------------------------------


def _assign(
    session: Session,
    actor: User,
    reservation: Reservation,
    person_id: int,
    equipment_id: int,
    quantity: int,
    *,
    automatic: bool = False,
) -> int:
    """A zimmet due on the day the reservation ends; its id. No commit."""
    return assignments.issue_assignment(
        session,
        actor,
        assignments.AssignmentCreate(
            person_id=person_id,
            equipment_id=equipment_id,
            quantity=quantity,
            due_date=to_local(reservation.ends_at).date(),
        ),
        automatic=automatic,
    ).assignment_id


def add_requests(
    session: Session,
    actor: User,
    area,
    member: User,
    reservation: Reservation,
    items: Sequence[EquipmentItem],
    note: str | None,
) -> list[ReservationEquipmentRequest]:
    """Save the requests of a new booking and assign what is in stock. No commit."""
    rows = []
    # One fixed order, so two bookings never wait for each other's stock rows.
    for item in sorted(items, key=lambda item: item.equipment_id):
        _check_limit(session, area.area_type, item.equipment_id, item.quantity, "equipment")
        if not _is_active(inventory.get_equipment(session, item.equipment_id)):
            raise ValidationFailedError({"equipment": NOT_OFFERED})
        row = ReservationEquipmentRequest(
            reservation_id=reservation.reservation_id,
            equipment_id=item.equipment_id,
            requested_qty=item.quantity,
            note=note,
            status=EquipmentRequestStatus.BEKLIYOR,
            created_at=utc_now(),
        )
        try:
            with session.begin_nested():
                row.assignment_id = _assign(
                    session,
                    actor,
                    reservation,
                    member.person_id,
                    item.equipment_id,
                    item.quantity,
                    automatic=True,
                )
                row.status = EquipmentRequestStatus.ATANDI
        except BusinessRuleError:
            pass  # not enough stock (BR-04) or an overdue zimmet (BR-09): Depo decides
        rows.append(row)
    repository.add_all(session, rows)
    if note or any(row.status == EquipmentRequestStatus.BEKLIYOR for row in rows):
        for user_id in repository.active_depo_user_ids(session):
            notifications.notify_user(
                session,
                user_id,
                "Yeni ekipman talebi",
                f"{member.full_name}, {area.name}, {format_datetime(reservation.starts_at)}: "
                "ekipman talebi incelemenizi bekliyor.",
                entity_type="reservation",
                entity_id=reservation.reservation_id,
            )
    return rows


def cancel_requests(
    session: Session, reservations: Sequence[Reservation], user_id: int | None, reason: str
) -> None:
    """The reservations were cancelled or postponed: requests to IPTAL, unused zimmets back.

    Equipment of a reservation that has started was handed out: it comes back as a normal return.
    """
    now = utc_now()
    not_started = {row.reservation_id for row in reservations if row.starts_at > now}
    for request in repository.open_requests_for_update(
        session, [row.reservation_id for row in reservations]
    ):
        if request.assignment_id and request.reservation_id in not_started:
            assignments.cancel_unused(session, request.assignment_id, user_id, reason)
        request.status = EquipmentRequestStatus.IPTAL
    session.flush()


# --- Depo -----------------------------------------------------------------------------------------


def _quantity(request: ReservationEquipmentRequest) -> int:
    return request.approved_qty or request.requested_qty


def may_approve(user: User) -> bool:
    return user.role.role_name == RoleName.DEPO_SORUMLUSU


def list_requests(
    session: Session, actor: User, params: PageParams, *, open_only: bool
) -> Page[EquipmentRequestOut]:
    """`open_only`: what waits for Depo, i.e. BEKLIYOR, or assigned but with a note not seen yet."""
    now = utc_now()
    page = paginate(session, repository.requests_query(now, open_only=open_only), params)
    items = []
    for request, reservation, member_name in page.items:
        product = inventory.get_equipment(session, request.equipment_id)
        area = facilities.get_facility(session, reservation.facility_id)
        limit = repository.equipment_limit(session, area.area_type, request.equipment_id)
        waiting = request.status == EquipmentRequestStatus.BEKLIYOR
        assigned = request.status == EquipmentRequestStatus.ATANDI
        active = reservation.status == ReservationStatus.AKTIF
        changeable = assigned and active and reservation.starts_at > now
        items.append(
            EquipmentRequestOut(
                request_id=request.request_id,
                facility_name=area.name,
                member_name=member_name,
                starts_at=reservation.starts_at,
                ends_at=reservation.ends_at,
                equipment_name=product.name,
                unit=product.unit,
                requested_qty=request.requested_qty,
                approved_qty=request.approved_qty,
                note=request.note,
                status=request.status,
                max_qty=limit.max_qty if limit else 0,
                # An assigned request can keep what it already has.
                available_qty=product.stock_qty + (_quantity(request) if assigned else 0),
                can_approve=may_approve(actor)
                and (changeable or (waiting and active and reservation.ends_at > now)),
                can_reject=changeable or waiting,
            )
        )
    return Page[EquipmentRequestOut](
        items=items, total=page.total, page=page.page, page_size=page.page_size
    )


def _locked_request(
    session: Session, request_id: int
) -> tuple[ReservationEquipmentRequest, Reservation, User]:
    """Member, reservation, request: the lock order of a cancellation."""
    found = repository.get_request(session, request_id)
    if found is None:
        raise NotFoundError(REQUEST_NOT_FOUND)
    member_user_id = repository.get_reservation(session, found.reservation_id).member_user_id
    member = repository.get_user(session, member_user_id, for_update=True)
    reservation = repository.get_reservation(session, found.reservation_id, for_update=True)
    request = repository.get_request(session, request_id, for_update=True)
    if request.status not in (EquipmentRequestStatus.BEKLIYOR, EquipmentRequestStatus.ATANDI):
        raise ConflictError(ALREADY_DECIDED)
    return request, reservation, member


def _take_back(
    session: Session,
    request: ReservationEquipmentRequest,
    reservation: Reservation,
    actor: User,
    reason: str,
) -> None:
    if reservation.starts_at <= utc_now() or not assignments.cancel_unused(
        session, request.assignment_id, actor.user_id, reason
    ):
        raise ConflictError(ALREADY_HANDED_OUT)


def _decide(
    session: Session,
    actor: User,
    request: ReservationEquipmentRequest,
    reservation: Reservation,
    status: EquipmentRequestStatus,
    action: AuditAction,
    title: str,
    details: dict,
    message_end: str,
) -> None:
    request.status = status
    request.decided_by = actor.user_id
    request.decided_at = utc_now()
    product = inventory.get_equipment(session, request.equipment_id)
    area = facilities.get_facility(session, reservation.facility_id)
    audit.log(
        session,
        actor.user_id,
        action,
        ENTITY,
        request.request_id,
        {"reservation_id": reservation.reservation_id, "equipment": product.name, **details},
    )
    notifications.notify_user(
        session,
        reservation.member_user_id,
        title,
        f"{area.name}, {format_datetime(reservation.starts_at)} randevunuz: {product.name}"
        f"{message_end}",
        entity_type="reservation",
        entity_id=reservation.reservation_id,
    )
    session.commit()


def approve(session: Session, actor: User, request_id: int, quantity: int) -> None:
    """Assign `quantity` (stock BR-04, limit, BR-09); an assigned request gets the new quantity."""
    request, reservation, member = _locked_request(session, request_id)
    if reservation.status != ReservationStatus.AKTIF or reservation.ends_at <= utc_now():
        raise ConflictError(RESERVATION_OVER)
    area = facilities.get_facility(session, reservation.facility_id)
    _check_limit(session, area.area_type, request.equipment_id, quantity, "quantity")
    assigned = request.status == EquipmentRequestStatus.ATANDI
    if not assigned or quantity != _quantity(request):
        with session.begin_nested():  # no stock for the new quantity: the old zimmet stays
            if assigned:
                _take_back(session, request, reservation, actor, "Ekipman adedi değiştirildi.")
            request.assignment_id = _assign(
                session, actor, reservation, member.person_id, request.equipment_id, quantity
            )
        request.approved_qty = quantity if quantity != request.requested_qty else None
    _decide(
        session,
        actor,
        request,
        reservation,
        EquipmentRequestStatus.ATANDI,
        AuditAction.EQUIPMENT_REQUEST_ASSIGNED,
        "Ekipman talebiniz onaylandı",
        {"requested_qty": request.requested_qty, "quantity": quantity},
        f", {quantity} adet ayrıldı.",
    )


def reject(session: Session, actor: User, request_id: int, reason: str) -> None:
    """The table has no reason column: the audit log and the member's notification keep it."""
    request, reservation, _member = _locked_request(session, request_id)
    if request.status == EquipmentRequestStatus.ATANDI:
        _take_back(session, request, reservation, actor, reason)
    _decide(
        session,
        actor,
        request,
        reservation,
        EquipmentRequestStatus.REDDEDILDI,
        AuditAction.EQUIPMENT_REQUEST_REJECTED,
        "Ekipman talebiniz reddedildi",
        {"reason": reason},
        f" talebi reddedildi. Gerekçe: {reason}",
    )
