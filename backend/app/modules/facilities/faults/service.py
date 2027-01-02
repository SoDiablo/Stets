"""Faults (reports, transitions, scrap, unusable equipment) — service layer.

Owner: Hilana (hilananassar). Filled by: [F5] #21 (M2-HIL-05), [F6] #22 (repair, M2-HIL-06).

Business rules live here. Functions other modules call (integration-map, binding
names):
    create_fault_from_return(session, equipment_id, qty, assignment_id, reported_by,
                             description, severity) -> fault_id

Other modules import only this file — never repository.py or models.py.

Rules (FR-33, FR-34, FR-35, BR-10, BR-14; SRS §8.4, integration-map F3):
- Every role reports faults. A fault belongs to exactly one equipment item or one facility; an
  equipment fault needs the affected quantity (> 0).
- A warehouse equipment fault moves the quantity to faulty stock through Lina's
  inventory.mark_faulty(source="DEPO") (stock −qty, faulty +qty; 409 BR-01 if the usable stock is
  smaller — team policy P-07). Damaged returns come from Hussam through create_fault_from_return →
  mark_faulty(source="IADE"). Faulty units are never assignable (BR-10, Lina's assert_assignable).
- Status flow (FR-34): ACIK → INCELEMEDE → ONARIMDA → COZULDU, one step at a time; anything else
  is 409. COZULDU is final (team policy P-07); HURDA is final (BR-14). Only Teknik Personel moves a
  fault; every transition writes FAULT_STATUS_CHANGED.
- Repair completion ([F6] #22, FR-36): COZULDU sets resolved_at; for an equipment fault the
  affected quantity returns to usable stock through inventory.restore_from_repair, so it can be
  assigned again.
- Inventory functions are called through their published signatures (integration-map §2) and
  imported when first needed.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import BusinessRuleError, NotFoundError, ValidationFailedError
from app.core.models import User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.time import utc_now
from app.modules.facilities.facilities import service as facilities_service
from app.modules.facilities.facilities.service import AreaType, FacilityStatus
from app.modules.facilities.faults import repository
from app.modules.facilities.faults.models import (
    FaultReport,
    FaultSeverity,
    FaultStatus,
    RoomFaultDegree,
    ScrapRequest,
    ScrapRequestStatus,
)
from app.modules.facilities.faults.schemas import FaultCreate, FaultTransition

ENTITY = "fault_report"


# --- P3-Hi4 (#133): what happens after a Büyük fault closes a changing room ---------------------
# Notifying the sport area's members and postponing their reservations needs the reservations
# module, which `facilities` may not import (test_import_graph.py). So the reservations side
# registers its handler here at start-up (app/main.py, like the scheduler jobs) and report_fault
# calls it inside its own transaction, before the commit.


@dataclass(frozen=True)
class ClosedRoom:
    """A changing room that a Büyük fault has just closed (ACIK -> ARIZALI)."""

    fault_id: int
    room_id: int
    room_name: str
    sport_area_id: int
    alternative_room_names: tuple[str, ...]


# Returns how many reservations were postponed, or None when nothing was postponed (an
# alternative room exists). Must not commit.
ClosedRoomHandler = Callable[[Session, User, ClosedRoom], int | None]
_closed_room_handler: ClosedRoomHandler | None = None


def register_closed_room_handler(handler: ClosedRoomHandler) -> None:
    """Set the function run after a Büyük fault closes a changing room (one handler)."""
    global _closed_room_handler
    _closed_room_handler = handler


STATUS_LABELS: dict[FaultStatus, str] = {
    FaultStatus.ACIK: "Açık",
    FaultStatus.INCELEMEDE: "İncelemede",
    FaultStatus.ONARIMDA: "Onarımda",
    FaultStatus.COZULDU: "Çözüldü",
    FaultStatus.HURDA: "Hurda",
}
# FR-34: the only allowed next step of each open status.
NEXT_STATUS: dict[FaultStatus, FaultStatus] = {
    FaultStatus.ACIK: FaultStatus.INCELEMEDE,
    FaultStatus.INCELEMEDE: FaultStatus.ONARIMDA,
    FaultStatus.ONARIMDA: FaultStatus.COZULDU,
}

FAULT_NOT_FOUND = "Arıza kaydı bulunamadı."
FACILITY_NOT_FOUND = "Saha bulunamadı."
ONE_TARGET = "Arıza bir ekipmana veya bir sahaya bağlanmalıdır; ikisine birden bağlanamaz."
QTY_REQUIRED = "Ekipman arızasında etkilenen miktar zorunludur."
QTY_ONLY_FOR_EQUIPMENT = "Saha arızasında etkilenen miktar girilmez."
SCRAPPED_IS_FINAL = "Hurdaya ayrılmış arıza kaydının durumu değiştirilemez."
RESOLVED_IS_FINAL = "Çözülmüş arıza kaydı kapanmıştır; durumu değiştirilemez."
WRONG_STEP = "Arıza {current} durumundan {wanted} durumuna geçemez. Sıradaki adım: {next}."
# UI-6 / F2: only one pending scrap request per fault.
PENDING_SCRAP_EXISTS = "Bu arıza için bekleyen bir hurda talebi var."
# UI-6 / F2: the request cannot exceed the faulty quantity the fault still covers.
SCRAP_OVER_FAULTY = "Hurda miktarı arızanın kapsadığı miktardan fazla olamaz."
# P3-Hi4 (#133): changing-room fault degree.
DEGREE_REQUIRED = "Soyunma odası arızası için derece seçin: Küçük veya Büyük."
DEGREE_ONLY_FOR_ROOMS = "Arıza derecesi yalnızca soyunma odası arızalarında seçilir."
BIG_FAULT_REASON = "Büyük arıza bildirildi (arıza #{}); oda kullanıma kapatıldı."


def _inventory() -> Any:
    """Lina's inventory service (integration-map §2), imported when first needed."""
    from app.modules.inventory import service as inventory_service

    return inventory_service


# --- Reading -------------------------------------------------------------------------------------


def _equipment_label(session: Session, equipment_id: int) -> tuple[str | None, str | None]:
    equipment = _inventory().get_equipment(session, equipment_id)
    return equipment.name, equipment.serial_no


def fault_out(
    session: Session,
    fault: FaultReport,
    facility_name: str | None,
    reporter_name: str,
    labels: dict[int, tuple[str | None, str | None]] | None = None,
) -> dict[str, Any]:
    equipment_name = serial_no = None
    if fault.equipment_id is not None:
        labels = labels if labels is not None else {}
        if fault.equipment_id not in labels:
            labels[fault.equipment_id] = _equipment_label(session, fault.equipment_id)
        equipment_name, serial_no = labels[fault.equipment_id]
    return {
        "fault_id": fault.fault_id,
        "target": "EKIPMAN" if fault.equipment_id is not None else "SAHA",
        "equipment_id": fault.equipment_id,
        "equipment_name": equipment_name,
        "serial_no": serial_no,
        "facility_id": fault.facility_id,
        "facility_name": facility_name,
        "description": fault.description,
        "severity": fault.severity,
        "affected_qty": fault.affected_qty,
        "room_fault_degree": fault.room_fault_degree,
        "status": fault.status,
        "reported_by": fault.reported_by,
        "reported_by_name": reporter_name,
        "reported_at": fault.reported_at,
        "resolved_at": fault.resolved_at,
        "resolution_note": fault.resolution_note,
        "scrap_requested_at": fault.scrap_requested_at,
    }


def list_faults(
    session: Session,
    params: PageParams,
    *,
    status: FaultStatus | None = None,
    open_only: bool = False,
    severity: FaultSeverity | None = None,
    target: str | None = None,
    facility_id: int | None = None,
    equipment_id: int | None = None,
    sort: str | None = None,
) -> Page[Any]:
    """FR-34: fault list, newest first by default."""
    statement = repository.faults_query(
        status=status,
        open_only=open_only,
        severity=severity,
        target=target,
        facility_id=facility_id,
        equipment_id=equipment_id,
    )
    statement = apply_sort(
        statement, sort, repository.SORT_FIELDS, default="-reported_at"
    ).order_by(FaultReport.fault_id.desc())
    rows = paginate(session, statement, params)
    labels: dict[int, tuple[str | None, str | None]] = {}
    items = [
        fault_out(session, fault, facility_name, reporter, labels)
        for fault, facility_name, reporter in rows.items
    ]
    return Page(items=items, total=rows.total, page=rows.page, page_size=rows.page_size)


def list_unusable_equipment(
    session: Session,
    params: PageParams,
    *,
    q: str | None = None,
    category_id: int | None = None,
    status: str | None = None,
    reason: str | None = None,
    sort: str = "name",
) -> Page[Any]:
    """FR-37: return equipment that is faulty, scrapped, or passive."""
    from app.modules.inventory import service as inventory_service

    equipment_page = inventory_service.list_equipment(
        session,
        PageParams(page=1, page_size=100),
        q=q,
        category_id=category_id,
        status=status,
    )
    faults = repository.open_equipment_faults(session)
    items = []
    for item in equipment_page.items:
        equipment_reason = (
            "hurdaya_ayrilmis"
            if item["status"] == "HURDA"
            else "pasif"
            if item["status"] == "PASIF"
            else "arizali"
            if item["faulty_qty"] > 0 or item["equipment_id"] in faults
            else None
        )
        if equipment_reason is None or (reason and equipment_reason != reason):
            continue
        fault_count, fault_ids, reported_at = faults.get(item["equipment_id"], (0, [], None))
        items.append(
            {
                **item,
                "open_fault_count": fault_count,
                "reason": equipment_reason,
                "fault_ids": fault_ids,
                "reported_at": reported_at,
            }
        )
    reverse = sort.startswith("-")
    key = sort.lstrip("-")
    if key == "faulty_qty":
        items.sort(key=lambda item: item["faulty_qty"], reverse=reverse)
    else:
        items.sort(key=lambda item: item["name"], reverse=reverse)
    start = params.offset
    return Page(
        items=items[start : start + params.page_size],
        total=len(items),
        page=params.page,
        page_size=params.page_size,
    )


def _fault_or_404(session: Session, fault_id: int, *, for_update: bool = False) -> FaultReport:
    fault = repository.get_fault(session, fault_id, for_update=for_update)
    if fault is None:
        raise NotFoundError(FAULT_NOT_FOUND)
    return fault


def _out(session: Session, fault: FaultReport) -> dict[str, Any]:
    facility = (
        repository.get_facility(session, fault.facility_id)
        if fault.facility_id is not None
        else None
    )
    return fault_out(
        session,
        fault,
        facility.name if facility is not None else None,
        repository.user_name(session, fault.reported_by),
    )


def get_fault(session: Session, fault_id: int) -> dict[str, Any]:
    fault = _fault_or_404(session, fault_id)
    result = _out(session, fault)
    # UI-6 / F2: the fault detail shows the scrap request history to every role.
    result["scrap_requests"] = [
        _scrap_request_out(request, requester_name, decider_name)
        for request, requester_name, decider_name in repository.scrap_requests_with_names(
            session, fault_id=fault_id
        )
    ]
    return result


def _scrap_request_out(
    request: ScrapRequest, requester_name: str, decider_name: str | None = None
) -> dict[str, Any]:
    return {
        "request_id": request.request_id,
        "fault_id": request.fault_id,
        "equipment_id": request.equipment_id,
        "quantity": request.quantity,
        "reason": request.reason,
        "requested_by": request.requested_by,
        "requested_at": request.requested_at,
        "status": request.status.value,
        "decided_by": request.decided_by,
        "decided_at": request.decided_at,
        "decision_note": request.decision_note,
        "requested_by_name": requester_name,
        "decided_by_name": decider_name,
    }


def _scrap_request_with_names(session: Session, request_id: int) -> dict[str, Any]:
    """One scrap request as the API returns it, with the requester's and decider's names."""
    request, requester_name, decider_name = repository.scrap_requests_with_names(
        session, request_id=request_id
    )[0]
    return _scrap_request_out(request, requester_name, decider_name)


def _remaining_scrap_qty(session: Session, fault: FaultReport) -> int:
    """The faulty quantity of the fault that is not covered by a request yet (UI-6 / F2).

    The fault covers `affected_qty` units. Every request that is still waiting or already
    approved takes a part of it; the rest can still be requested.
    """
    covered = fault.affected_qty or 0
    taken = repository.requested_scrap_qty(session, fault.fault_id)
    return max(0, covered - taken)


def create_scrap_request(session: Session, actor: User, fault_id: int, data) -> dict[str, Any]:
    """Teknik Personel asks to scrap faulty units (FR-36); the Depo Sorumlusu decides (P3-L4)."""
    fault = _fault_or_404(session, fault_id)
    if fault.equipment_id is None:
        raise BusinessRuleError("BR-14", "Saha arızası hurdaya ayrılamaz.", {})
    if fault.status in (FaultStatus.COZULDU, FaultStatus.HURDA):
        raise BusinessRuleError(
            "BR-14", "Tamamlanmış veya hurdaya ayrılmış arıza için talep açılamaz.", {}
        )
    # UI-6 / F2: one pending request per fault.
    if repository.pending_scrap_request(session, fault_id) is not None:
        raise BusinessRuleError("BR-14", PENDING_SCRAP_EXISTS, {})
    # UI-6 / F2: the request cannot exceed the faulty quantity the fault still covers.
    remaining = _remaining_scrap_qty(session, fault)
    if data.quantity > remaining:
        raise BusinessRuleError(
            "BR-01",
            SCRAP_OVER_FAULTY,
            {"remaining": remaining, "requested": data.quantity},
        )
    request = ScrapRequest(
        fault_id=fault.fault_id,
        equipment_id=fault.equipment_id,
        quantity=data.quantity,
        reason=data.reason,
        requested_by=actor.user_id,
        status=ScrapRequestStatus.BEKLIYOR,
        requested_at=utc_now(),
    )
    session.add(request)
    fault.scrap_requested_by = actor.user_id
    fault.scrap_requested_at = utc_now()
    audit.log(
        session,
        actor.user_id,
        AuditAction.FAULT_SCRAP_REQUESTED,
        ENTITY,
        fault_id,
        {"quantity": data.quantity},
    )
    session.commit()
    return _scrap_request_with_names(session, request.request_id)


def list_scrap_requests(session: Session, status: str | None = None) -> list[dict[str, Any]]:
    """Scrap requests with the requester's and decider's names (Depo Sorumlusu decides; the
    Yönetici can still read the list - P3-L4)."""
    return [
        _scrap_request_out(request, requester_name, decider_name)
        for request, requester_name, decider_name in repository.scrap_requests_with_names(
            session, status=status
        )
    ]


def decide_scrap_request(
    session: Session, actor: User, request_id: int, approve: bool, note: str | None
) -> dict[str, Any]:
    """The Depo Sorumlusu approves or rejects a waiting request (P3-L4; the role is checked by the
    router). Approval scraps the units through inventory.scrap, sets the fault to HURDA (final,
    BR-14) and writes FAULT_SCRAPPED - all in one transaction."""
    request = repository.scrap_request(session, request_id)
    if request is None:
        raise NotFoundError("Hurda talebi bulunamadı.")
    if request.status != ScrapRequestStatus.BEKLIYOR:
        raise BusinessRuleError("BR-14", "Hurda talebi daha önce karara bağlandı.", {})
    fault = _fault_or_404(session, request.fault_id)
    if fault.status in (FaultStatus.COZULDU, FaultStatus.HURDA):
        raise BusinessRuleError("BR-14", "Tamamlanmış veya hurdaya ayrılmış arıza onaylanamaz.", {})
    request.decided_by = actor.user_id
    request.decided_at = utc_now()
    request.decision_note = note
    if approve:
        _inventory().scrap(
            session, request.equipment_id, request.quantity, actor.user_id, fault.fault_id
        )
        fault.status = FaultStatus.HURDA
        fault.scrap_approved_by = actor.user_id
        fault.scrap_approved_at = utc_now()
        request.status = ScrapRequestStatus.ONAYLANDI
        audit.log(
            session,
            actor.user_id,
            AuditAction.FAULT_SCRAPPED,
            ENTITY,
            fault.fault_id,
            {"request_id": request_id},
        )
    else:
        if not note or not note.strip():
            raise ValidationFailedError({"note": "Ret gerekçesi zorunludur."})
        request.status = ScrapRequestStatus.REDDEDILDI
    session.commit()
    return _scrap_request_with_names(session, request.request_id)


# --- Reporting (every role) ----------------------------------------------------------------------


def report_fault(session: Session, actor: User, data: FaultCreate) -> dict[str, Any]:
    """FR-33, FR-35 / SRS §8.4: a new ACIK fault; an equipment fault moves stock to faulty."""
    if (data.equipment_id is None) == (data.facility_id is None):
        raise ValidationFailedError({"equipment_id": ONE_TARGET, "facility_id": ONE_TARGET})
    if data.equipment_id is not None and data.affected_qty is None:
        raise ValidationFailedError({"affected_qty": QTY_REQUIRED})
    room = None
    if data.facility_id is not None:
        if data.affected_qty is not None:
            raise ValidationFailedError({"affected_qty": QTY_ONLY_FOR_EQUIPMENT})
        facility = repository.get_facility(session, data.facility_id)
        if facility is None:
            raise NotFoundError(FACILITY_NOT_FOUND)
        if facility.area_type == AreaType.SOYUNMA_ODASI:
            room = facility
    else:
        _inventory().get_equipment(session, data.equipment_id)  # 404 if unknown
    # P3-Hi4 (#133): a changing-room fault has a degree (Küçük / Büyük); nothing else has one.
    if room is not None and data.room_fault_degree is None:
        raise ValidationFailedError({"room_fault_degree": DEGREE_REQUIRED})
    if room is None and data.room_fault_degree is not None:
        raise ValidationFailedError({"room_fault_degree": DEGREE_ONLY_FOR_ROOMS})
    if (
        room is not None
        and data.room_fault_degree == RoomFaultDegree.BUYUK
        and room.parent_facility_id is not None
    ):
        # The sport area first, before anything is written: two major faults in rooms of one area
        # run one after the other, so neither reporter is offered the room the other one closes.
        # (Writing the fault row takes a shared lock on the room; locking later would deadlock.)
        facilities_service.get_facility(session, room.parent_facility_id, for_update=True)

    fault = repository.add_fault(
        session,
        FaultReport(
            equipment_id=data.equipment_id,
            facility_id=data.facility_id,
            reported_by=actor.user_id,
            description=data.description,
            severity=data.severity,
            affected_qty=data.affected_qty,
            room_fault_degree=data.room_fault_degree,
            status=FaultStatus.ACIK,
            reported_at=utc_now(),
        ),
    )
    if room is not None and fault.room_fault_degree == RoomFaultDegree.BUYUK:
        # Locked like every other status change, so a parallel change is not lost.
        room = facilities_service.get_facility(session, room.facility_id, for_update=True)
    closed_now = False
    if (
        room is not None
        and fault.room_fault_degree == RoomFaultDegree.BUYUK
        and room.status == FacilityStatus.ACIK
    ):
        # KAPSAM 4 / #133: a major fault closes the room (Arızalı); it reopens under BR-12 once
        # the fault is solved. A minor fault keeps it open.
        facilities_service.set_status(
            session, actor, room, FacilityStatus.ARIZALI, BIG_FAULT_REASON.format(fault.fault_id)
        )
        closed_now = True
    if fault.equipment_id is not None:
        # FR-35, BR-10: stock −qty, faulty +qty (409 BR-01 if the usable stock is smaller).
        _inventory().mark_faulty(
            session, fault.equipment_id, fault.affected_qty, actor.user_id, fault.fault_id, "DEPO"
        )
    audit.log(
        session,
        actor.user_id,
        AuditAction.FAULT_REPORTED,
        ENTITY,
        fault.fault_id,
        {
            "equipment_id": fault.equipment_id,
            "facility_id": fault.facility_id,
            "severity": fault.severity,
            "affected_qty": fault.affected_qty,
            "room_fault_degree": fault.room_fault_degree,
            "source": "DEPO" if fault.equipment_id is not None else "SAHA",
        },
    )
    # Kusai (#133): after a major changing-room fault, the reporter sees the open rooms of the
    # same sport area that can be used instead. Read before the commit, in the same transaction,
    # with their latest committed status (the sport area is locked above).
    alternatives = (
        [
            {"facility_id": other.facility_id, "name": other.name}
            for other in facilities_service.alternative_changing_rooms(
                session, room, for_update=True
            )
        ]
        if room is not None and fault.room_fault_degree == RoomFaultDegree.BUYUK
        else []
    )
    postponed_count = None
    if (
        closed_now
        and room is not None
        and room.parent_facility_id is not None
        and _closed_room_handler is not None
    ):
        # Kusai (#133): an open alternative -> staff and today's members are told which room to
        # use; none -> the sport area closes until the end of today (the #132 postponement).
        # Only when this report closed the room: a repeated report changes and sends nothing.
        postponed_count = _closed_room_handler(
            session,
            actor,
            ClosedRoom(
                fault_id=fault.fault_id,
                room_id=room.facility_id,
                room_name=room.name,
                sport_area_id=room.parent_facility_id,
                alternative_room_names=tuple(item["name"] for item in alternatives),
            ),
        )
    session.commit()
    return {
        **_out(session, fault),
        "alternative_rooms": alternatives,
        "postponed_count": postponed_count,
    }


def create_fault_from_return(
    session: Session,
    equipment_id: int,
    qty: int,
    assignment_id: int,
    reported_by: int,
    description: str,
    severity: FaultSeverity | str,
) -> int:
    """Record a fault for equipment returned damaged (HASARLI) and return its fault_id.

    Called by the assignments module for a damaged return (FR-20, BR-08; integration-map §3,
    flow F2). Runs inside the caller's transaction and never commits.

    Args:
        session: the caller's database session.
        equipment_id: the returned equipment.
        qty: number of damaged units (> 0); stored as the fault's affected_qty.
        assignment_id: the assignment the units were returned from.
        reported_by: user_id of the user who received the return.
        description: what is wrong with the units.
        severity: a FaultSeverity code — DUSUK, ORTA or YUKSEK.

    Returns:
        The fault_id of the new fault report (status ACIK).

    The units go to faulty stock through inventory.mark_faulty(source="IADE"): faulty_qty +qty,
    stock_qty unchanged (D-04).
    """
    if qty <= 0:
        raise ValidationFailedError({"quantity": "Hasarlı miktar 0'dan büyük olmalıdır."})
    try:
        severity = FaultSeverity(severity)
    except ValueError:
        raise ValidationFailedError({"severity": "Geçersiz öncelik."}) from None
    text = " ".join((description or "").split()) or "İade sırasında hasar bildirildi."

    fault = repository.add_fault(
        session,
        FaultReport(
            equipment_id=equipment_id,
            reported_by=reported_by,
            description=text[:1000],
            severity=severity,
            affected_qty=qty,
            status=FaultStatus.ACIK,
            reported_at=utc_now(),
        ),
    )
    # BR-08, D-04: the damaged units are added to faulty stock; usable stock does not change.
    _inventory().mark_faulty(session, equipment_id, qty, reported_by, fault.fault_id, "IADE")
    audit.log(
        session,
        reported_by,
        AuditAction.FAULT_REPORTED,
        ENTITY,
        fault.fault_id,
        {
            "equipment_id": equipment_id,
            "severity": severity,
            "affected_qty": qty,
            "source": "IADE",
            "assignment_id": assignment_id,
        },
    )
    return fault.fault_id


# --- Status flow (Teknik Personel) ---------------------------------------------------------------


def _check_step(fault: FaultReport, wanted: FaultStatus) -> None:
    """FR-34 / BR-14: one step forward from an open status; final statuses never change."""
    if fault.status == FaultStatus.HURDA:
        raise BusinessRuleError("BR-14", SCRAPPED_IS_FINAL)
    if fault.status == FaultStatus.COZULDU:
        raise BusinessRuleError("FR-34", RESOLVED_IS_FINAL)
    expected = NEXT_STATUS[fault.status]
    if wanted != expected:
        raise BusinessRuleError(
            "FR-34",
            WRONG_STEP.format(
                current=STATUS_LABELS[fault.status],
                wanted=STATUS_LABELS[wanted],
                next=STATUS_LABELS[expected],
            ),
            {"status": fault.status, "allowed": [expected]},
        )


def change_status(
    session: Session, actor: User, fault_id: int, data: FaultTransition
) -> dict[str, Any]:
    """FR-34: move the fault one step; FAULT_STATUS_CHANGED is audited."""
    fault = _fault_or_404(session, fault_id, for_update=True)
    wanted = FaultStatus(data.to_status)
    _check_step(fault, wanted)

    old_status = fault.status
    if wanted == FaultStatus.COZULDU:
        # FR-35 / FR-36 (SRS §8.4, integration-map F3 step 3a): the repair is finished.
        if fault.equipment_id is not None:
            # [F6] #22: the repaired units go back from faulty to usable stock (faulty −n,
            # stock +n, ONARIM movement with the fault_id, D-31) and can be assigned again.
            # Called first: if the inventory refuses, the fault stays as it was.
            _inventory().restore_from_repair(
                session, fault.equipment_id, fault.affected_qty, actor.user_id, fault.fault_id
            )
        fault.resolved_at = utc_now()
        fault.resolution_note = data.note
    fault.status = wanted

    audit.log(
        session,
        actor.user_id,
        AuditAction.FAULT_STATUS_CHANGED,
        ENTITY,
        fault.fault_id,
        {"old": old_status, "new": wanted, "note": data.note},
    )
    session.commit()
    return _out(session, fault)
