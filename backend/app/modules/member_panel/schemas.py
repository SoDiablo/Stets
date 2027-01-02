"""Member panel — response schemas (P3-K2). Owner: Kusai."""

from datetime import date, time

from pydantic import BaseModel

from app.core.time import UtcDateTime
from app.modules.reservations.service import EquipmentRequestStatus, ReservationStatus
from app.modules.subscriptions.service import PaymentStatus, SubscriptionType


class EquipmentRequestOut(BaseModel):
    equipment_name: str
    requested_qty: int
    approved_qty: int | None
    status: EquipmentRequestStatus


class MyReservation(BaseModel):
    reservation_id: int
    facility_name: str
    starts_at: UtcDateTime
    ends_at: UtcDateTime
    status: ReservationStatus
    status_reason: str | None
    can_cancel: bool
    # The used hour is given back when the member cancels before this moment.
    free_cancel_until: UtcDateTime
    equipment: list[EquipmentRequestOut]


class MyReservations(BaseModel):
    upcoming: list[MyReservation]
    past: list[MyReservation]


class CancelResult(BaseModel):
    credit_returned: bool


class NextPeriod(BaseModel):
    starts_on: date
    ends_on: date


class MySubscription(BaseModel):
    subscription_id: int
    subscription_type: SubscriptionType
    facility_name: str | None
    starts_on: date
    ends_on: date
    days_left: int  # negative in the grace period
    grace_ends_on: date
    package_hours: int | None
    remaining_hours: int | None
    fixed_weekday: int | None  # 0 = Monday
    fixed_start_time: time | None
    payment_status: PaymentStatus
    renewal_requested: bool
    has_started: bool  # False: the next period of a renewal, or one sold in advance
    next_period: NextPeriod  # what a renewal would open


class MySubscriptions(BaseModel):
    subscriptions: list[MySubscription]
    makeup_hours: int
