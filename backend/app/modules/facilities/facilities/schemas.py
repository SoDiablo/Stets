"""Facilities (definition, status, status history, availability) — request/response schemas.

Owner: Hilana (hilananassar). Filled by: M2-HIL-01.

Field names and shapes follow api-contracts §6; Turkish messages (NFR-09).
"""

from datetime import date, time
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.time import UtcDateTime
from app.modules.facilities.facilities.models import AreaType, FacilityStatus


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


def _local_time(value: time | None) -> time | None:
    if value is not None and value.tzinfo is not None:
        raise ValueError("Saat, saat dilimi olmadan girilmelidir.")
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
ParentId = Annotated[int | None, Field(gt=0)]
WorkingHour = Annotated[time | None, AfterValidator(_local_time)]


class FacilityCreate(BaseModel):
    """`POST /facilities` - a new facility always starts as ACIK (database default).

    P3-Hi1 (#130): `area_type` is required. A support area (changing room, shower, common area)
    names the sport area it serves in `parent_facility_id`; a sport area has none.
    """

    model_config = ConfigDict(extra="forbid")

    name: Name
    facility_type: FacilityType
    area_type: AreaType
    parent_facility_id: ParentId = None
    qr_enabled: bool = False
    surface_type: SurfaceType = None
    location: Location = None
    capacity: Capacity = None
    # P3-H1 (#121): working hours in local time; the service fills the default when not sent.
    opens_at: WorkingHour = None
    closes_at: WorkingHour = None


class FacilityUpdate(BaseModel):
    """`PATCH /facilities/{id}` - partial; the status changes only through `/status` (FR-25).

    `name`, `facility_type`, `area_type`, `qr_enabled` and the working hours cannot be cleared;
    the optional fields (including `parent_facility_id`) are cleared with `null`.
    """

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    facility_type: FacilityType | None = None
    area_type: AreaType | None = None
    parent_facility_id: ParentId = None
    qr_enabled: bool | None = None
    surface_type: SurfaceType = None
    location: Location = None
    capacity: Capacity = None
    opens_at: WorkingHour = None
    closes_at: WorkingHour = None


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
    area_type: AreaType
    parent_facility_id: int | None
    qr_enabled: bool
    opens_at: time
    closes_at: time


class SupportAreaOut(BaseModel):
    """A support area linked to a sport area (P3-Hi1), listed on the sport area's detail."""

    model_config = ConfigDict(from_attributes=True)

    facility_id: int
    name: str
    area_type: AreaType
    status: FacilityStatus


class FacilityDetailOut(FacilityOut):
    """`GET /facilities/{id}` - the facility plus the figures of the detail screen (§9.5)."""

    last_maintenance_date: date | None
    next_maintenance_date: date | None
    open_fault_count: int
    # P3-Hi1 (#130): the sport area a support area serves, and the support areas of a sport area.
    parent_facility_name: str | None
    support_areas: list[SupportAreaOut]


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
