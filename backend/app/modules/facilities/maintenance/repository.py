"""Maintenance (plans and records) — database access.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Queries only, no business rules. Only this module's service.py imports it.
No delete function here (see core/deletion.py): plans are deactivated (is_active=false)
and maintenance records are never edited or deleted (BR-15).
"""

from datetime import date
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.models import User
from app.modules.facilities.facilities.models import Facility
from app.modules.facilities.maintenance.models import (
    MaintenancePlan,
    MaintenanceRecord,
    MaintenanceType,
)

PLAN_SORT_FIELDS: dict[str, Any] = {
    "next_date": MaintenancePlan.next_date,
    "last_date": MaintenancePlan.last_date,
    "period_days": MaintenancePlan.period_days,
    "maintenance_type": MaintenancePlan.maintenance_type,
    "facility_name": Facility.name,
}


def get_facility(session: Session, facility_id: int) -> Facility | None:
    return session.get(Facility, facility_id)


# --- Plans -------------------------------------------------------------------------------------


def plans_query(
    *,
    facility_id: int | None = None,
    is_active: bool | None = None,
    maintenance_type: MaintenanceType | None = None,
    due_on_or_before: date | None = None,
) -> Select[Any]:
    """Plans with the facility name (without order)."""
    statement = select(MaintenancePlan, Facility.name).join(
        Facility, Facility.facility_id == MaintenancePlan.facility_id
    )
    if facility_id is not None:
        statement = statement.where(MaintenancePlan.facility_id == facility_id)
    if is_active is not None:
        statement = statement.where(MaintenancePlan.is_active.is_(is_active))
    if maintenance_type is not None:
        statement = statement.where(MaintenancePlan.maintenance_type == maintenance_type)
    if due_on_or_before is not None:
        statement = statement.where(MaintenancePlan.next_date <= due_on_or_before)
    return statement


def get_plan(session: Session, plan_id: int, *, for_update: bool = False) -> MaintenancePlan | None:
    return session.get(MaintenancePlan, plan_id, with_for_update=for_update)


def add_plan(session: Session, plan: MaintenancePlan) -> MaintenancePlan:
    session.add(plan)
    session.flush()
    session.refresh(plan)
    return plan


# --- Records (insert and read only, BR-15) -----------------------------------------------------

RECORD_SORT_FIELDS: dict[str, Any] = {
    "maintenance_date": MaintenanceRecord.maintenance_date,
    "maintenance_type": MaintenanceRecord.maintenance_type,
    "duration_min": MaintenanceRecord.duration_min,
}


def records_query(
    *,
    facility_id: int | None = None,
    equipment_id: int | None = None,
    maintenance_type: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Select[Any]:
    """Records with the facility name (if any) and the performer's name (without order)."""
    statement = (
        select(MaintenanceRecord, Facility.name, User.full_name)
        .join(User, User.user_id == MaintenanceRecord.performed_by)
        .outerjoin(Facility, Facility.facility_id == MaintenanceRecord.facility_id)
    )
    if facility_id is not None:
        statement = statement.where(MaintenanceRecord.facility_id == facility_id)
    if equipment_id is not None:
        statement = statement.where(MaintenanceRecord.equipment_id == equipment_id)
    if maintenance_type:
        statement = statement.where(MaintenanceRecord.maintenance_type == maintenance_type)
    if date_from is not None:
        statement = statement.where(MaintenanceRecord.maintenance_date >= date_from)
    if date_to is not None:
        statement = statement.where(MaintenanceRecord.maintenance_date <= date_to)
    return statement


def add_record(session: Session, record: MaintenanceRecord) -> MaintenanceRecord:
    session.add(record)
    session.flush()
    session.refresh(record)
    return record


def user_name(session: Session, user_id: int) -> str:
    return session.scalar(select(User.full_name).where(User.user_id == user_id)) or ""
