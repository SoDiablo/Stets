"""Facilities (definition, status, status history, availability) — service layer.

Owner: Hilana (hilananassar). Filled by: M2-HIL-01.

Business rules live here. Functions other modules call (integration-map, binding
names):
    list_available(session)

Other modules import only this file — never repository.py or models.py.

- Only the Yönetici defines and edits facilities (FR-23, BR-17); the router enforces the role.
- A used facility is never deleted (#178); it is closed with the status KAPALI (team policy P-04).
- A status change needs a reason and writes one history row (D-05) and one audit row (FR-25).
- Reopening (BR-12, team policy D-13), checked on every change to ACIK whatever the current
  status (#50 — e.g. BAKIMDA → KAPALI → ACIK must not bypass it): no open fault on the facility,
  and, if it ever entered BAKIMDA, a maintenance record dated on or after the day it last did.
"""

from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit, deletion
from app.core.audit import AuditAction
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError, ValidationFailedError
from app.core.models import User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.time import to_local, utc_now
from app.modules.facilities.facilities import repository
from app.modules.facilities.facilities.models import (
    # Re-exported for other modules (P3-F0); they never import models.py.
    SUPPORT_AREA_TYPES as SUPPORT_AREA_TYPES,
)
from app.modules.facilities.facilities.models import (
    AreaType as AreaType,
)
from app.modules.facilities.facilities.models import (
    Facility,
    FacilityClosure,
    FacilityStatus,
    FacilityStatusHistory,
)
from app.modules.facilities.facilities.schemas import (
    FacilityCreate,
    FacilityStatusChange,
    FacilityUpdate,
)

ENTITY = "facility"

deletion.register(
    deletion.Kind.FACILITY,
    deletion.Rule(Facility, ENTITY, creation=frozenset({AuditAction.FACILITY_CREATED})),
)

FACILITY_NOT_FOUND = "Saha bulunamadı."
NAME_TAKEN = "Bu adla kayıtlı bir saha zaten var."
SAME_STATUS = "Saha zaten bu durumda."
REQUIRED = "Bu alan boş olamaz."
OPEN_FAULT = "Sahada kapatılmamış arıza kaydı var. Arıza çözülmeden saha kullanıma açılamaz."
NO_MAINTENANCE = (
    "Saha bakıma alındıktan sonra bakım kaydı girilmedi. "
    "Bakım kaydedilmeden saha kullanıma açılamaz."
)
# P3-Hi1 (#130): support areas (changing room, shower, common area) belong to a sport area.
PARENT_REQUIRED = "Destek alanı bir spor alanına bağlanmalıdır."
PARENT_NOT_ALLOWED = "Spor alanı başka bir alana bağlanamaz."
PARENT_SELF = "Alan kendisine bağlanamaz."
PARENT_NOT_FOUND = "Bağlanacak spor alanı bulunamadı."
PARENT_NOT_SPORT = (
    "Destek alanı yalnızca bir spor alanına bağlanabilir, başka bir destek alanına bağlanamaz."
)
# P3-H1 (#121): working hours (local time) used when a new area is saved without them.
DEFAULT_OPENS_AT = time(8)
DEFAULT_CLOSES_AT = time(23)
HOURS_ORDER = "Kapanış saati açılış saatinden sonra olmalıdır."
QR_ONLY_SPORT = "QR girişi yalnızca spor alanlarında açılabilir."
HAS_SUPPORT_AREAS = (
    "Bu alana bağlı destek alanları var; destek alanı türüne çevrilemez. "
    "Önce bağlı alanları başka bir spor alanına bağlayın."
)


# --- Reading -------------------------------------------------------------------------------------


def list_facilities(
    session: Session,
    params: PageParams,
    *,
    q: str | None = None,
    status: FacilityStatus | None = None,
    facility_type: str | None = None,
    area_type: AreaType | None = None,
    area_group: str | None = None,
    available_only: bool = False,
    sort: str | None = None,
) -> Page[Any]:
    """FR-24, FR-26: `available_only` keeps only facilities that are open for use (ACIK).

    P3-Hi1: `area_type` filters one area type, `area_group` sport (SPOR) or support (DESTEK) areas.
    """
    statement = repository.facilities_query(
        q=q,
        status=status,
        facility_type=facility_type,
        area_type=area_type,
        area_group=area_group,
    )
    if available_only:
        statement = statement.where(Facility.status == FacilityStatus.ACIK)
    statement = apply_sort(statement, sort, repository.SORT_FIELDS, default="name").order_by(
        Facility.facility_id
    )
    return paginate(session, statement, params)


def list_available(session: Session) -> list[Facility]:
    """Facilities that can be used now (status ACIK), by name (FR-26)."""
    statement = (
        repository.facilities_query(status=FacilityStatus.ACIK)
        .order_by(Facility.name)
        .order_by(Facility.facility_id)
    )
    return list(session.scalars(statement))


def _facility_or_404(session: Session, facility_id: int, *, for_update: bool = False) -> Facility:
    facility = repository.get_facility(session, facility_id, for_update=for_update)
    if facility is None:
        raise NotFoundError(FACILITY_NOT_FOUND)
    return facility


def get_facility_detail(session: Session, facility_id: int) -> dict[str, Any]:
    """The facility plus last/next maintenance date and open fault count (screen 9.5)."""
    facility = _facility_or_404(session, facility_id)
    parent = (
        repository.get_facility(session, facility.parent_facility_id)
        if facility.parent_facility_id is not None
        else None
    )
    return {
        "facility_id": facility.facility_id,
        "name": facility.name,
        "facility_type": facility.facility_type,
        "surface_type": facility.surface_type,
        "location": facility.location,
        "capacity": facility.capacity,
        "status": facility.status,
        "area_type": facility.area_type,
        "parent_facility_id": facility.parent_facility_id,
        "qr_enabled": facility.qr_enabled,
        "opens_at": facility.opens_at,
        "closes_at": facility.closes_at,
        "last_maintenance_date": repository.last_maintenance_date(session, facility_id),
        "next_maintenance_date": repository.next_maintenance_date(session, facility_id),
        "open_fault_count": repository.open_fault_count(session, facility_id),
        "parent_facility_name": parent.name if parent is not None else None,
        "support_areas": repository.support_areas(session, facility_id),
    }


def list_status_history(session: Session, facility_id: int, params: PageParams) -> Page[Any]:
    """Status changes of one facility, newest first (FR-25, D-05)."""
    _facility_or_404(session, facility_id)
    rows = paginate(session, repository.status_history_query(facility_id), params)
    items = [
        {
            "history_id": entry.history_id,
            "facility_id": entry.facility_id,
            "old_status": entry.old_status,
            "new_status": entry.new_status,
            "reason": entry.reason,
            "changed_by": entry.changed_by,
            "changed_by_name": full_name,
            "changed_at": entry.changed_at,
        }
        for entry, full_name in rows.items
    ]
    return Page(items=items, total=rows.total, page=rows.page, page_size=rows.page_size)


# --- Definition (Yönetici) -----------------------------------------------------------------------


def _ensure_name_free(session: Session, name: str, except_facility_id: int | None = None) -> None:
    if repository.name_taken(session, name, except_facility_id=except_facility_id):
        raise ConflictError(NAME_TAKEN, details={"fields": {"name": NAME_TAKEN}})


def _check_area_link(
    session: Session,
    area_type: AreaType,
    parent_facility_id: int | None,
    facility_id: int | None = None,
) -> None:
    """P3-Hi1 (#130): a support area is linked to exactly one sport area; a sport area to none.

    The parent row is locked, so it cannot become a support area in the same moment.
    """
    field = "parent_facility_id"
    if area_type not in SUPPORT_AREA_TYPES:
        # A sport area keeps any support areas linked to it.
        if parent_facility_id is not None:
            raise ValidationFailedError({field: PARENT_NOT_ALLOWED})
        return
    if facility_id is not None and repository.has_support_areas(session, facility_id):
        raise ValidationFailedError({"area_type": HAS_SUPPORT_AREAS})
    if parent_facility_id is None:
        raise ValidationFailedError({field: PARENT_REQUIRED})
    if parent_facility_id == facility_id:
        raise ValidationFailedError({field: PARENT_SELF})
    parent = repository.get_facility(session, parent_facility_id, for_update=True)
    if parent is None:
        raise ValidationFailedError({field: PARENT_NOT_FOUND})
    if parent.area_type in SUPPORT_AREA_TYPES:
        raise ValidationFailedError({field: PARENT_NOT_SPORT})


def _check_qr(area_type: AreaType, qr_enabled: bool) -> None:
    """P3-H4: a member is let into the sport area; its changing room has no gate of its own."""
    if qr_enabled and area_type in SUPPORT_AREA_TYPES:
        raise ValidationFailedError({"qr_enabled": QR_ONLY_SPORT})


def _check_hours(opens_at: time, closes_at: time) -> None:
    if closes_at <= opens_at:
        raise ValidationFailedError({"closes_at": HOURS_ORDER})


def create_facility(session: Session, actor: User, data: FacilityCreate) -> Facility:
    """FR-23: a new facility; it starts as ACIK. P3-Hi1: area type and parent are checked."""
    _ensure_name_free(session, data.name)
    _check_area_link(session, data.area_type, data.parent_facility_id)
    _check_qr(data.area_type, data.qr_enabled)
    values = data.model_dump()
    values["opens_at"] = data.opens_at or DEFAULT_OPENS_AT
    values["closes_at"] = data.closes_at or DEFAULT_CLOSES_AT
    _check_hours(values["opens_at"], values["closes_at"])
    facility = repository.add_facility(session, Facility(**values, status=FacilityStatus.ACIK))
    audit.log(
        session,
        actor.user_id,
        AuditAction.FACILITY_CREATED,
        ENTITY,
        facility.facility_id,
        {
            "name": facility.name,
            "facility_type": facility.facility_type,
            "area_type": facility.area_type,
            "parent_facility_id": facility.parent_facility_id,
            "qr_enabled": facility.qr_enabled,
        },
    )
    session.commit()
    return facility


def update_facility(
    session: Session, actor: User, facility_id: int, data: FacilityUpdate
) -> Facility:
    """FR-23: only the fields that are sent change; the status is changed by `change_status`."""
    facility = _facility_or_404(session, facility_id, for_update=True)
    sent = data.model_dump(include=data.model_fields_set)

    cleared = [
        field
        for field in (
            "name",
            "facility_type",
            "area_type",
            "qr_enabled",
            "opens_at",
            "closes_at",
        )
        if field in sent and sent[field] is None
    ]
    if cleared:
        raise ValidationFailedError(dict.fromkeys(cleared, REQUIRED))
    if "name" in sent and sent["name"] != facility.name:
        _ensure_name_free(session, sent["name"], except_facility_id=facility.facility_id)
    # P3-Hi1: the link is checked only when it changes, so editing other fields of an older area
    # keeps working.
    if "area_type" in sent or "parent_facility_id" in sent:
        _check_area_link(
            session,
            sent.get("area_type", facility.area_type),
            sent.get("parent_facility_id", facility.parent_facility_id),
            facility.facility_id,
        )

    if "area_type" in sent or "qr_enabled" in sent:
        _check_qr(
            sent.get("area_type", facility.area_type), sent.get("qr_enabled", facility.qr_enabled)
        )
    if "opens_at" in sent or "closes_at" in sent:
        _check_hours(
            sent.get("opens_at", facility.opens_at), sent.get("closes_at", facility.closes_at)
        )

    changes = {
        field: {"old": getattr(facility, field), "new": value}
        for field, value in sent.items()
        if getattr(facility, field) != value
    }
    for field, change in changes.items():
        setattr(facility, field, change["new"])
    if changes:
        audit.log(
            session, actor.user_id, AuditAction.FACILITY_UPDATED, ENTITY, facility_id, changes
        )
    session.commit()
    return facility


# --- Status (Yönetici, Teknik Personel) ----------------------------------------------------------


def _check_reopening(session: Session, facility: Facility) -> None:
    """BR-12 with the approved reading of D-13 (a team policy, not SRS text).

    Checked on every change to ACIK, whatever the current status (#50): the conditions belong to
    the facility, not to its current status, so going through KAPALI (or ARIZALI) first must not
    skip them.
    """
    # 1. No open fault (ACIK, INCELEMEDE, ONARIMDA) on the facility.
    open_faults = repository.open_fault_count(session, facility.facility_id)
    if open_faults:
        raise BusinessRuleError("BR-12", OPEN_FAULT, {"open_faults": open_faults})

    # 2. No pending maintenance: if the facility ever entered BAKIMDA, a maintenance record
    #    dated on or after the day it last did must exist. Earlier cycles do not count.
    entered_at = repository.last_entered_at(session, facility.facility_id, FacilityStatus.BAKIMDA)
    if entered_at is None and facility.status != FacilityStatus.BAKIMDA:
        return  # never in maintenance: nothing is pending
    since = to_local(entered_at).date() if entered_at is not None else None
    if not repository.maintenance_recorded_since(session, facility.facility_id, since):
        details = {"maintenance_since": since} if since is not None else None
        raise BusinessRuleError("BR-12", NO_MAINTENANCE, details)


def change_status(
    session: Session, actor: User, facility_id: int, data: FacilityStatusChange
) -> Facility:
    """FR-25: new status with a mandatory reason; history row (D-05) and audit row."""
    facility = _facility_or_404(session, facility_id, for_update=True)
    old_status = facility.status
    if data.status == old_status:
        raise ValidationFailedError({"status": SAME_STATUS})
    if data.status == FacilityStatus.ACIK:
        _check_reopening(session, facility)
    set_status(session, actor, facility, data.status, data.reason)
    session.commit()
    return facility


def set_status(
    session: Session, actor: User, facility: Facility, new_status: FacilityStatus, reason: str
) -> None:
    """Change the status with one history row (D-05) and one audit row, in the caller's
    transaction (no commit). Used by `change_status` and by a major changing-room fault (P3-Hi4)."""
    old_status = facility.status
    facility.status = new_status
    repository.add_status_history(
        session,
        FacilityStatusHistory(
            facility_id=facility.facility_id,
            old_status=old_status,
            new_status=new_status,
            reason=reason,
            changed_by=actor.user_id,
            changed_at=utc_now(),
        ),
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.FACILITY_STATUS_CHANGED,
        ENTITY,
        facility.facility_id,
        {"old": old_status, "new": new_status, "reason": reason},
    )


def alternative_changing_rooms(
    session: Session, room: Facility, *, for_update: bool = False
) -> list[Facility]:
    """P3-Hi4 (#133): other open (Kullanıma Açık) changing rooms of the same sport area, by name.

    `for_update` locks the rooms and reads their latest committed status; use it after locking
    the sport area, so a room another caller is closing at the same time is not suggested.
    """
    if room.parent_facility_id is None:
        return []
    return [
        other
        for other in repository.support_areas(
            session, room.parent_facility_id, for_update=for_update
        )
        if other.facility_id != room.facility_id
        and other.area_type == AreaType.SOYUNMA_ODASI
        and other.status == FacilityStatus.ACIK
    ]


# --- Proje 3 interfaces (P3-F0) --------------------------------------------------------------


def is_closed(session: Session, facility_id: int, starts_at: datetime, ends_at: datetime) -> bool:
    """True if an active closure range overlaps [starts_at, ends_at) (UTC). Used by P3-H1.

    P3-Hi3 (#132). Times are naive UTC like the database; an aware datetime is converted first.
    Both ranges are half-open: a closure ending at 18:00 does not block an 18:00 start. Passive
    closures (is_active = false) do not count. An empty range (ends_at <= starts_at) overlaps
    nothing. Read-only.
    """
    starts_at, ends_at = _naive_utc(starts_at), _naive_utc(ends_at)
    if ends_at <= starts_at:
        return False
    return repository.active_closure_overlaps(session, facility_id, starts_at, ends_at)


def _naive_utc(value: datetime) -> datetime:
    return value if value.tzinfo is None else value.astimezone(UTC).replace(tzinfo=None)


CLOSURE_REASON_MAX = 500
CLOSURE_RANGE = "Kapanış bitişi başlangıcından sonra olmalıdır."
CLOSURE_REASON = "Kapanış için gerekçe yazın."
CLOSURE_REASON_LONG = f"Gerekçe en fazla {CLOSURE_REASON_MAX} karakter olabilir."


def list_closures(session: Session, facility_id: int, params: PageParams) -> Page[Any]:
    """P3-Hi3 (#132): closures of one area, newest first, with the creator's name. 404 for an
    unknown area."""
    _facility_or_404(session, facility_id)
    rows = paginate(session, repository.closures_query(facility_id), params)
    items = [
        {
            "closure_id": closure.closure_id,
            "starts_at": closure.starts_at,
            "ends_at": closure.ends_at,
            "reason": closure.reason,
            "created_by_name": full_name,
        }
        for closure, full_name in rows.items
    ]
    return Page(items=items, total=rows.total, page=rows.page, page_size=rows.page_size)


def create_closure(
    session: Session,
    actor: User,
    facility_id: int,
    starts_at: datetime,
    ends_at: datetime,
    reason: str,
    *,
    fault_id: int | None = None,
    plan_id: int | None = None,
) -> FacilityClosure:
    """P3-Hi3 (#132): a closed range [starts_at, ends_at) for an area, for a fault or maintenance.

    Runs inside the caller's transaction and never commits: the reservations side
    (`reservations/postponement.py`) records the closure and postpones the reservations it hits
    in one transaction. Times are stored as naive UTC. 404 for an unknown area.
    """
    facility = _facility_or_404(session, facility_id, for_update=True)
    starts_at, ends_at = _naive_utc(starts_at), _naive_utc(ends_at)
    fields: dict[str, str] = {}
    if ends_at <= starts_at:
        fields["ends_at"] = CLOSURE_RANGE
    reason = (reason or "").strip()
    if not reason:
        fields["reason"] = CLOSURE_REASON
    elif len(reason) > CLOSURE_REASON_MAX:
        fields["reason"] = CLOSURE_REASON_LONG
    if fields:
        raise ValidationFailedError(fields)
    return repository.add_closure(
        session,
        FacilityClosure(
            facility_id=facility.facility_id,
            starts_at=starts_at,
            ends_at=ends_at,
            reason=reason,
            fault_id=fault_id,
            plan_id=plan_id,
            created_by=actor.user_id,
        ),
    )


def get_facility(session: Session, facility_id: int, *, for_update: bool = False) -> Facility:
    """One area for the QR gate (P3-K4): name and qr_enabled. 404 when unknown."""
    return _facility_or_404(session, facility_id, for_update=for_update)


def list_qr_areas(session: Session) -> list[Facility]:
    """Areas where QR entry is on (P3-K4), by name."""
    return list(
        session.scalars(
            select(Facility).where(Facility.qr_enabled.is_(True)).order_by(Facility.name)
        )
    )
