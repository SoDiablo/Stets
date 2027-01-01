"""Reservations — request/response schemas (P3-H1). Owner: Hussam."""

import enum
from datetime import date, time
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.time import UtcDateTime
from app.modules.facilities.facilities.service import AreaType
from app.modules.reservations.models import EquipmentRequestStatus, ReservationStatus
from app.modules.subscriptions.service import SubscriptionType

# Courts are booked by the hour. Pool and fitness are open areas: unlimited subscription and QR.
BOOKABLE_AREA_TYPES = frozenset(
    {AreaType.HALI_SAHA, AreaType.BASKETBOL, AreaType.TENIS, AreaType.VOLEYBOL}
)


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


class MemberSubscriptionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    subscription_id: int
    subscription_type: SubscriptionType
    ends_on: date
    remaining_hours: int | None  # PAKET only


class MemberBookingInfo(BaseModel):
    """What the desk sees about a member before booking for them. Staff only."""

    user_id: int
    full_name: str
    email: str
    phone: str | None  # of the person record: the booking rule checks that one
    is_active: bool
    has_overdue_assignment: bool
    has_open_assignment_exception: bool
    subscriptions: list[MemberSubscriptionInfo]
    makeup_hours: int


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


class EquipmentItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    equipment_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class ReservationCreate(BaseModel):
    """`POST /reservations`. Staff name the member; a member books only for themself."""

    model_config = ConfigDict(extra="forbid")

    facility_id: int = Field(gt=0)
    starts_at: AwareDatetime
    member_user_id: int | None = Field(default=None, gt=0)
    equipment: list[EquipmentItem] = Field(default=[], max_length=20)
    equipment_note: str | None = Field(default=None, max_length=500)  # to Depo

    @field_validator("equipment")
    @classmethod
    def each_product_once(cls, value: list[EquipmentItem]) -> list[EquipmentItem]:
        if len({item.equipment_id for item in value}) != len(value):
            raise ValueError("Aynı ekipman birden fazla kez seçilemez.")
        return value

    @model_validator(mode="after")
    def note_belongs_to_a_request(self) -> Self:
        self.equipment_note = (self.equipment_note or "").strip() or None
        if self.equipment_note and not self.equipment:
            raise ValueError("Depo notu için en az bir ekipman seçin.")
        return self


class RequestedEquipment(BaseModel):
    equipment_id: int
    status: EquipmentRequestStatus


class ReservationCreated(BaseModel):
    reservation_id: int
    facility_name: str
    starts_at: UtcDateTime
    ends_at: UtcDateTime
    equipment: list[RequestedEquipment]


class EquipmentOption(BaseModel):
    equipment_id: int
    name: str
    unit: str
    max_qty: int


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


class EquipmentLimitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area_type: AreaType
    equipment_id: int = Field(gt=0)
    max_qty: int = Field(gt=0, le=1000)

    @field_validator("area_type")
    @classmethod
    def only_courts(cls, value: AreaType) -> AreaType:
        if value not in BOOKABLE_AREA_TYPES:
            raise ValueError("Bu alan türü için randevu alınmaz.")
        return value


class EquipmentLimitOut(BaseModel):
    area_type: AreaType
    equipment_id: int
    equipment_name: str
    unit: str
    max_qty: int


class EquipmentRequestOut(BaseModel):
    """One row of the Depo screen."""

    request_id: int
    facility_name: str
    member_name: str
    starts_at: UtcDateTime
    ends_at: UtcDateTime
    equipment_name: str
    unit: str
    requested_qty: int
    approved_qty: int | None
    note: str | None
    status: EquipmentRequestStatus
    max_qty: int
    available_qty: int
    can_approve: bool
    can_reject: bool


class EquipmentRequestApprove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(gt=0)


class EquipmentRequestReject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=180)]
