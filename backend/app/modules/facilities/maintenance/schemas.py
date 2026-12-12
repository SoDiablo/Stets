"""Maintenance (plans and records) — request/response schemas.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Field names and shapes follow api-contracts §6; Turkish messages (NFR-09).
"""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.facilities.maintenance.models import MaintenanceType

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
    `is_active=false` deactivates the plan (plans are never deleted)."""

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
