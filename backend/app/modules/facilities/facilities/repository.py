"""Facilities (definition, status, status history, availability) — database access.

Owner: Hilana (hilananassar). Filled by: M2-HIL-01.

Queries only, no business rules. Only this module's service.py imports it.
No delete function exists: facilities are closed with the status KAPALI (team policy P-04).
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.models import User
from app.modules.facilities.facilities.models import (
    Facility,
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
}

# A fault still "open" for BR-12 (D-13): not yet COZULDU or HURDA.
OPEN_FAULT_STATUSES = (FaultStatus.ACIK, FaultStatus.INCELEMEDE, FaultStatus.ONARIMDA)


def facilities_query(
    *,
    q: str | None = None,
    status: FacilityStatus | None = None,
    facility_type: str | None = None,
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
    return statement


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
