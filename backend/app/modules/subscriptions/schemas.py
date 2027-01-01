"""Subscriptions — request schemas (Pydantic). Owner: Lina (P3-L1). Turkish messages (NFR-09).

Fixed-hour (SABIT_SAAT) subscriptions are opened together with their reservations from the
reservations side (reservations/fixed_slots.py), so they are not created through this schema.
"""

from datetime import date, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from app.core.time import UtcDateTime
from app.modules.subscriptions.models import (
    CreditMovementType,
    CreditPool,
    PaymentStatus,
    SubscriptionStatus,
    SubscriptionType,
)
from app.modules.subscriptions.periods import SubscriptionPeriod

PACKAGE_HOURS_REQUIRED = "Paket abonelikte aylık saat hakkı zorunludur."
PACKAGE_HOURS_ONLY_FOR_PACKAGE = "Saat hakkı yalnızca paket abonelikte girilir."
PERIOD_ORDER = "Bitiş tarihi başlangıç tarihinden önce olamaz."
PACKAGE_HOURS_POSITIVE = "Saat hakkı 1 veya daha büyük bir tam sayı olmalıdır."
# Technical limit of the INT column, so an absurd number is a 400 and not a database error.
# Not a business limit: none is decided for the hours of a package.
INT_COLUMN_MAX = 2_147_483_647


class SubscriptionCreate(BaseModel):
    """A SINIRSIZ or PAKET subscription defined on a member's account (P3-L1, #125).

    Field validators (not one model validator), so each message comes back under its own field
    name (`details.fields.ends_on`, `details.fields.package_hours`) and the form can show it there.
    Fields are validated in declaration order, so `ends_on` and `package_hours` see the fields
    above them.
    """

    model_config = ConfigDict(extra="forbid")

    member_user_id: int = Field(ge=1)
    subscription_type: Literal[SubscriptionType.SINIRSIZ, SubscriptionType.PAKET]
    starts_on: date
    ends_on: date
    # PAKET: hours of the period (database CHECK package_hours > 0).
    package_hours: int | None = Field(default=None, validate_default=True)

    @field_validator("ends_on")
    @classmethod
    def _period_order(cls, ends_on: date, info: ValidationInfo) -> date:
        starts_on = info.data.get("starts_on")
        if starts_on is not None and ends_on < starts_on:
            raise ValueError(PERIOD_ORDER)
        return ends_on

    @field_validator("package_hours")
    @classmethod
    def _package_hours(cls, hours: int | None, info: ValidationInfo) -> int | None:
        subscription_type = info.data.get("subscription_type")
        if subscription_type == SubscriptionType.PAKET:
            if hours is None:
                raise ValueError(PACKAGE_HOURS_REQUIRED)
            if not 1 <= hours <= INT_COLUMN_MAX:
                raise ValueError(PACKAGE_HOURS_POSITIVE)
        elif hours is not None:
            raise ValueError(PACKAGE_HOURS_ONLY_FOR_PACKAGE)
        return hours


FIXED_TIME_ON_THE_HOUR = "Başlangıç saati tam saat olmalıdır (ör. 21:00)."


class FixedSlotPeriod(BaseModel):
    """The weekly hour of a SABIT_SAAT subscription over its period (the preview needs only
    this; no member yet)."""

    model_config = ConfigDict(extra="forbid")

    facility_id: int = Field(ge=1)
    starts_on: date
    ends_on: date
    fixed_weekday: int = Field(ge=0, le=6)  # 0 = Monday
    fixed_start_time: time  # local, one-hour slot

    @field_validator("ends_on")
    @classmethod
    def _period_order(cls, ends_on: date, info: ValidationInfo) -> date:
        starts_on = info.data.get("starts_on")
        if starts_on is not None and ends_on < starts_on:
            raise ValueError(PERIOD_ORDER)
        return ends_on

    @field_validator("fixed_start_time")
    @classmethod
    def _on_the_hour(cls, value: time) -> time:
        if value.minute or value.second or value.microsecond:
            raise ValueError(FIXED_TIME_ON_THE_HOUR)
        return value


class FixedSubscriptionCreate(FixedSlotPeriod):
    """A SABIT_SAAT subscription: every week the same day and hour in one area (KAPSAM decision
    9). Opened by reservations/fixed_slots.py together with all its reservations."""

    member_user_id: int = Field(ge=1)


class SubscriptionOut(BaseModel):
    """One subscription in the staff list (GET /subscriptions)."""

    subscription_id: int
    member_user_id: int
    member_name: str
    member_email: str
    subscription_type: SubscriptionType
    # The area id (SABIT_SAAT). Only the id: this module may not read facilities.
    facility_id: int | None
    starts_on: date
    ends_on: date
    grace_days: int
    grace_ends_on: date
    # Where the dates stand today (Europe/Istanbul); independent of `status`, which the daily
    # closing job (P3-L3) sets. BITTI with status AKTIF = past the grace period, not closed yet.
    period: SubscriptionPeriod
    package_hours: int | None
    remaining_hours: int | None  # PAKET only: balance of its credit movements
    fixed_weekday: int | None  # SABIT_SAAT only, 0 = Monday
    fixed_start_time: time | None  # SABIT_SAAT only, local time
    payment_status: PaymentStatus
    paid_at: UtcDateTime | None  # set when staff mark it paid (P3-L2)
    status: SubscriptionStatus
    created_at: UtcDateTime
    created_by_name: str


class CreditMovementOut(BaseModel):
    movement_id: int
    movement_type: CreditMovementType
    pool: CreditPool
    hours: int  # negative for KULLANIM
    reservation_id: int | None
    note: str | None
    created_at: UtcDateTime
    created_by_name: str | None  # None: written by the system


class SubscriptionDetailOut(SubscriptionOut):
    """GET /subscriptions/{id}: the subscription, the member's make-up balance (TELAFI, on the
    account, not on the subscription) and the package's credit movements, newest first."""

    paid_marked_by_name: str | None  # who marked it paid (P3-L2); None while pending
    member_makeup_hours: int
    movements: list[CreditMovementOut]
