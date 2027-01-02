"""Maintenance (plans and records) — request/response schemas.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Field names and shapes follow api-contracts §6; Turkish messages (NFR-09).
"""

from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.modules.facilities.maintenance.models import MaintenanceType


def _required_text(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("Bu alan boş olamaz.")
    return value


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


# BR-11: the period is 1–365 days (database CHECK period_days_range).
PeriodDays = Annotated[int, Field(ge=1, le=365)]

# Derived due state of a plan (team policy P-06; same window as FR-30).
PlanDueState = Literal["PLANLANDI", "BAKIM_YAKLASIYOR", "BAKIM_GECIKTI"]


class MaintenancePlanCreate(BaseModel):
    """`POST /maintenance-plans` (FR-27, FR-28, BR-11).

    With `last_date` the next date is calculated: `next_date = last_date + period_days`.
    Without it the user gives the first planned date as `next_date`.
    """

    model_config = ConfigDict(extra="forbid")

    facility_id: int = Field(gt=0)
    maintenance_type: MaintenanceType
    period_days: PeriodDays
    last_date: date | None = None
    next_date: date | None = None


class MaintenancePlanUpdate(BaseModel):
    """`PATCH /maintenance-plans/{id}` - a new period recalculates `next_date` (FR-28);
    `is_active=false` deactivates the plan (a used plan is never deleted)."""

    model_config = ConfigDict(extra="forbid")

    period_days: PeriodDays | None = None
    is_active: bool | None = None


class MaintenancePlanOut(BaseModel):
    plan_id: int
    facility_id: int
    facility_name: str
    maintenance_type: MaintenanceType
    period_days: int
    last_date: date | None
    next_date: date
    is_active: bool
    due_state: PlanDueState | None


# --- Maintenance records (FR-29, FR-31, FR-32, BR-13) -------------------------------------------

# A plan type (BICME …) or a free type for repairs of equipment / other facilities (FR-32).
RecordType = Annotated[str, Field(min_length=1, max_length=60), AfterValidator(_required_text)]
Materials = Annotated[str | None, Field(max_length=500), AfterValidator(_optional_text)]
Notes = Annotated[str | None, Field(max_length=1000), AfterValidator(_optional_text)]


class MaintenanceRecordCreate(BaseModel):
    """`POST /maintenance-records` — exactly one target (facility or equipment), date not in the
    future (BR-13). Records are never edited or deleted (BR-15)."""

    model_config = ConfigDict(extra="forbid")

    plan_id: int | None = Field(None, gt=0)
    facility_id: int | None = Field(None, gt=0)
    equipment_id: int | None = Field(None, gt=0)
    maintenance_type: RecordType
    maintenance_date: date
    materials_used: Materials = None
    duration_min: int | None = Field(None, gt=0)
    notes: Notes = None


class MaintenanceRecordOut(BaseModel):
    record_id: int
    plan_id: int | None
    facility_id: int | None
    facility_name: str | None
    equipment_id: int | None
    equipment_name: str | None
    serial_no: str | None
    maintenance_type: str
    maintenance_date: date
    materials_used: str | None
    duration_min: int | None
    notes: str | None
    performed_by: int
    performed_by_name: str


class MaintenanceRecordCreated(BaseModel):
    """`201 {record, plan?}` — `plan` carries the new next date (SRS §8.3)."""

    record: MaintenanceRecordOut
    plan: MaintenancePlanOut | None
