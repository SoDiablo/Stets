"""Facilities (definition, status, status history, availability) — request/response schemas.

Owner: Hilana (hilananassar). Filled by: M2-HIL-01.

Field names and shapes follow api-contracts §6; Turkish messages (NFR-09).
"""

from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.time import UtcDateTime
from app.modules.facilities.facilities.models import FacilityStatus


def _required_text(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("Bu alan boş olamaz.")
    return value


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def _reason(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Durum değişikliği için gerekçe yazın.")
    return value


Name = Annotated[str, Field(min_length=1, max_length=120), AfterValidator(_required_text)]
FacilityType = Annotated[str, Field(min_length=1, max_length=60), AfterValidator(_required_text)]
SurfaceType = Annotated[str | None, Field(max_length=60), AfterValidator(_optional_text)]
Location = Annotated[str | None, Field(max_length=190), AfterValidator(_optional_text)]
# Largest value of the MySQL INT column (facilities.capacity). Anything bigger cannot be stored;
# without this limit it reached the database and ended in a 500 (#51).
MYSQL_INT_MAX = 2_147_483_647

# capacity > 0 (FR-23; database CHECK capacity_positive) and storable in the INT column (#51).
Capacity = Annotated[int | None, Field(gt=0, le=MYSQL_INT_MAX)]
Reason = Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_reason)]


class FacilityCreate(BaseModel):
    """`POST /facilities` - a new facility always starts as ACIK (database default)."""

    model_config = ConfigDict(extra="forbid")

    name: Name
    facility_type: FacilityType
    surface_type: SurfaceType = None
    location: Location = None
    capacity: Capacity = None


class FacilityUpdate(BaseModel):
    """`PATCH /facilities/{id}` - partial; the status changes only through `/status` (FR-25).

    `name` and `facility_type` cannot be cleared; the optional fields are cleared with `null`.
    """

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    facility_type: FacilityType | None = None
    surface_type: SurfaceType = None
    location: Location = None
    capacity: Capacity = None


class FacilityStatusChange(BaseModel):
    """`POST /facilities/{id}/status` - the reason is mandatory (FR-25)."""

    model_config = ConfigDict(extra="forbid")

    status: FacilityStatus
    reason: Reason


class FacilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    facility_id: int
    name: str
    facility_type: str
    surface_type: str | None
    location: str | None
    capacity: int | None
    status: FacilityStatus


class FacilityDetailOut(FacilityOut):
    """`GET /facilities/{id}` - the facility plus the figures of the detail screen (§9.5)."""

    last_maintenance_date: date | None
    next_maintenance_date: date | None
    open_fault_count: int


class FacilityStatusHistoryOut(BaseModel):
    """One status change (D-05): old, new, reason, user and time."""

    history_id: int
    facility_id: int
    old_status: FacilityStatus | None
    new_status: FacilityStatus
    reason: str
    changed_by: int
    changed_by_name: str
    changed_at: UtcDateTime
