"""Reservations — request/response schemas (P3-H1). Owner: Hussam."""

import enum
from datetime import date, time

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.core.time import UtcDateTime
from app.modules.facilities.facilities.service import AreaType
from app.modules.reservations.models import ReservationStatus


class SlotState(enum.StrEnum):
    BOS = "BOS"
    DOLU = "DOLU"
    KAPALI = "KAPALI"  # inside a closure of the area
    GECMIS = "GECMIS"


class BookableArea(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    facility_id: int
    name: str
    area_type: AreaType
    location: str | None
    opens_at: time
    closes_at: time


class SlotOut(BaseModel):
    """Never says who booked: members see this table too."""

    starts_at: UtcDateTime
    ends_at: UtcDateTime
    state: SlotState


class DaySlots(BaseModel):
    day: date
    slots: list[SlotOut]


class SlotTable(BaseModel):
    facility_id: int
    last_day: date  # last day that can be booked now
    days: list[DaySlots]


class ReservationCreate(BaseModel):
    """`POST /reservations`. Staff name the member; a member books only for themself."""

    model_config = ConfigDict(extra="forbid")

    facility_id: int = Field(gt=0)
    starts_at: AwareDatetime
    member_user_id: int | None = Field(default=None, gt=0)


class ReservationCreated(BaseModel):
    reservation_id: int
    facility_name: str
    starts_at: UtcDateTime
    ends_at: UtcDateTime


class ReservationCancelled(BaseModel):
    credit_returned: bool


class ReservationOut(BaseModel):
    """One row of the staff list."""

    reservation_id: int
    facility_id: int
    facility_name: str
    member_user_id: int
    member_name: str
    created_by_name: str
    starts_at: UtcDateTime
    ends_at: UtcDateTime
    status: ReservationStatus
    status_reason: str | None
    is_fixed_hour: bool
    can_cancel: bool
