"""Facilities (definition, status, status history, availability) — database access.

Owner: Hilana (hilananassar). Filled by: M2-HIL-01.

Queries only, no business rules. Only this module's service.py imports it.
No delete function here (see core/deletion.py): facilities are closed with the
status KAPALI (team policy P-04).
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.models import User
from app.modules.facilities.facilities.models import (
    SUPPORT_AREA_TYPES,
    AreaType,
    Facility,
    FacilityClosure,
    FacilityStatus,
    FacilityStatusHistory,
)
from app.modules.facilities.faults.models import FaultReport, FaultStatus
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceRecord

SORT_FIELDS: dict[str, Any] = {
    "name": Facility.name,
    "facility_type": Facility.facility_type,
    "status": Facility.status,
    "capacity": Facility.capacity,
    "area_type": Facility.area_type,
}

# `area_group` filter (P3-Hi1): sport areas (reservable) or support areas (changing rooms, …).
AREA_GROUP_SPOR = "SPOR"
AREA_GROUP_DESTEK = "DESTEK"

# A fault still "open" for BR-12 (D-13): not yet COZULDU or HURDA.
OPEN_FAULT_STATUSES = (FaultStatus.ACIK, FaultStatus.INCELEMEDE, FaultStatus.ONARIMDA)


def facilities_query(
    *,
    q: str | None = None,
    status: FacilityStatus | None = None,
    facility_type: str | None = None,
    area_type: AreaType | None = None,
    area_group: str | None = None,
) -> Select[tuple[Facility]]:
    """Filtered facility list (without order). The search uses the column's
    utf8mb4_turkish_ci collation, so `i`/`İ` and `ı`/`I` match (D-27)."""
    statement = select(Facility)
    term = (q or "").strip()
    if term:
        statement = statement.where(Facility.name.contains(term, autoescape=True))
    if status is not None:
        statement = statement.where(Facility.status == status)
    if facility_type:
        statement = statement.where(Facility.facility_type == facility_type)
    if area_type is not None:
        statement = statement.where(Facility.area_type == area_type)
    if area_group == AREA_GROUP_SPOR:
        statement = statement.where(Facility.area_type.not_in(SUPPORT_AREA_TYPES))
    elif area_group == AREA_GROUP_DESTEK:
        statement = statement.where(Facility.area_type.in_(SUPPORT_AREA_TYPES))
    return statement


def support_areas(
    session: Session, parent_facility_id: int, *, for_update: bool = False
) -> list[Facility]:
    """Support areas linked to a sport area, by name (P3-Hi1). `for_update` locks them and reads
    their latest committed state (a plain read in MySQL sees the transaction's first snapshot)."""
    statement = (
        select(Facility)
        .where(Facility.parent_facility_id == parent_facility_id)
        .order_by(Facility.name, Facility.facility_id)
    )
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return list(session.scalars(statement))


def closures_query(facility_id: int) -> Select[Any]:
    """Closures of one facility with the creator's name, newest start first."""
    return (
        select(FacilityClosure, User.full_name)
        .join(User, User.user_id == FacilityClosure.created_by)
        .where(FacilityClosure.facility_id == facility_id)
        .order_by(FacilityClosure.starts_at.desc(), FacilityClosure.closure_id.desc())
    )


def add_closure(session: Session, closure: FacilityClosure) -> FacilityClosure:
    session.add(closure)
    session.flush()
    return closure


def active_closure_overlaps(
    session: Session, facility_id: int, starts_at: datetime, ends_at: datetime
) -> bool:
    """An active closure of the facility overlaps [starts_at, ends_at): both ranges half-open, so
    ranges that only touch (one ends when the other starts) do not overlap (P3-Hi3)."""
    statement = select(FacilityClosure.closure_id).where(
        FacilityClosure.facility_id == facility_id,
        FacilityClosure.is_active.is_(True),
        FacilityClosure.starts_at < ends_at,
        FacilityClosure.ends_at > starts_at,
    )
    return session.scalar(statement.limit(1)) is not None


def has_support_areas(session: Session, facility_id: int) -> bool:
    statement = select(Facility.facility_id).where(Facility.parent_facility_id == facility_id)
    return session.scalar(statement.limit(1)) is not None


def get_facility(
    session: Session, facility_id: int, *, for_update: bool = False
) -> Facility | None:
    return session.get(Facility, facility_id, with_for_update=for_update)


def name_taken(session: Session, name: str, *, except_facility_id: int | None = None) -> bool:
    """Same comparison as the UNIQUE index (Turkish collation, case-insensitive)."""
    statement = select(Facility.facility_id).where(Facility.name == name)
    if except_facility_id is not None:
        statement = statement.where(Facility.facility_id != except_facility_id)
    return session.scalar(statement.limit(1)) is not None


def add_facility(session: Session, facility: Facility) -> Facility:
    session.add(facility)
    session.flush()
    session.refresh(facility)
    return facility


def add_status_history(session: Session, entry: FacilityStatusHistory) -> FacilityStatusHistory:
    session.add(entry)
    session.flush()
    return entry


def status_history_query(facility_id: int) -> Select[Any]:
    """Newest change first, with the name of the user who made it."""
    return (
        select(FacilityStatusHistory, User.full_name)
        .join(User, User.user_id == FacilityStatusHistory.changed_by)
        .where(FacilityStatusHistory.facility_id == facility_id)
        .order_by(FacilityStatusHistory.changed_at.desc(), FacilityStatusHistory.history_id.desc())
    )


def last_entered_at(session: Session, facility_id: int, status: FacilityStatus) -> datetime | None:
    """When the facility last changed to `status` (from the status history)."""
    return session.scalar(
        select(func.max(FacilityStatusHistory.changed_at)).where(
            FacilityStatusHistory.facility_id == facility_id,
            FacilityStatusHistory.new_status == status,
        )
    )


def open_fault_count(session: Session, facility_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(FaultReport)
            .where(
                FaultReport.facility_id == facility_id,
                FaultReport.status.in_(OPEN_FAULT_STATUSES),
            )
        )
        or 0
    )


def maintenance_recorded_since(session: Session, facility_id: int, since: date | None) -> bool:
    """True if a maintenance record for the facility exists on or after `since` (any if None)."""
    statement = select(MaintenanceRecord.record_id).where(
        MaintenanceRecord.facility_id == facility_id
    )
    if since is not None:
        statement = statement.where(MaintenanceRecord.maintenance_date >= since)
    return session.scalar(statement.limit(1)) is not None


def last_maintenance_date(session: Session, facility_id: int) -> date | None:
    return session.scalar(
        select(func.max(MaintenanceRecord.maintenance_date)).where(
            MaintenanceRecord.facility_id == facility_id
        )
    )


def next_maintenance_date(session: Session, facility_id: int) -> date | None:
    """Earliest next date of the facility's active maintenance plans."""
    return session.scalar(
        select(func.min(MaintenancePlan.next_date)).where(
            MaintenancePlan.facility_id == facility_id,
            MaintenancePlan.is_active.is_(True),
        )
    )
