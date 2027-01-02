"""Subscriptions — request schemas (Pydantic). Owner: Lina (P3-L1). Turkish messages (NFR-09).

Fixed-hour (SABIT_SAAT) subscriptions are opened together with their reservations from the
reservations side (reservations/fixed_slots.py), so they are not created through this schema.
"""

from datetime import date, time
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.core.time import UtcDateTime
from app.modules.subscriptions.models import (
    CreditMovementType,
    CreditPool,
    PaymentMethod,
    PaymentStatus,
    SubscriptionStatus,
    SubscriptionType,
)
from app.modules.subscriptions.periods import SubscriptionPeriod
from app.modules.subscriptions.pricing import PaymentState

PACKAGE_HOURS_REQUIRED = "Paket abonelikte aylık saat hakkı zorunludur."
PACKAGE_HOURS_ONLY_FOR_PACKAGE = "Saat hakkı yalnızca paket abonelikte girilir."
PERIOD_ORDER = "Bitiş tarihi başlangıç tarihinden önce olamaz."
PACKAGE_HOURS_POSITIVE = "Saat hakkı 1 veya daha büyük bir tam sayı olmalıdır."
# Technical limit of the INT column, so an absurd number is a 400 and not a database error.
# Not a business limit: none is decided for the hours of a package.
INT_COLUMN_MAX = 2_147_483_647


Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
Text500 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
ONE_PRICE_RULE = "İndirim veya özel fiyat seçin; ikisi birlikte verilemez."


class PriceRules(BaseModel):
    """A discount or a price for this member only, for this period and for the next one. The plan's
    own price never changes, and the server calculates the final price."""

    model_config = ConfigDict(extra="forbid")

    discount_percent: Percent | None = None
    custom_price: Money | None = None
    price_reason: Text500 | None = None
    renewal_discount_percent: Percent | None = None
    renewal_price: Money | None = None

    @field_validator("custom_price", "renewal_price")
    @classmethod
    def _one_rule(cls, value: Decimal | None, info: ValidationInfo) -> Decimal | None:
        other = {
            "custom_price": "discount_percent",
            "renewal_price": "renewal_discount_percent",
        }[info.field_name]
        if value is not None and info.data.get(other) is not None:
            raise ValueError(ONE_PRICE_RULE)
        return value


class PlanChoice(PriceRules):
    """What every new subscription may carry; without `plan_id` it has no price (as before #175)."""

    plan_id: int | None = Field(default=None, ge=1)
    # Save although the member already has one of the same type on these dates.
    confirm_overlap: bool = False


class SubscriptionCreate(PlanChoice):
    """A SINIRSIZ or PAKET subscription defined on a member's account (P3-L1, #125).

    Field validators (not one model validator), so each message comes back under its own field
    name (`details.fields.ends_on`, `details.fields.package_hours`) and the form can show it there.
    Fields are validated in declaration order, so `ends_on` and `package_hours` see the fields
    above them.
    """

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


class FixedSubscriptionCreate(FixedSlotPeriod, PlanChoice):
    """A SABIT_SAAT subscription: every week the same day and hour in one area (KAPSAM decision
    9). Opened by reservations/fixed_slots.py together with all its reservations."""

    member_user_id: int = Field(ge=1)


class SubscriptionMoney(BaseModel):
    """Plan, price and payment of one subscription. Without a price (`price` None) only the payment
    status is known."""

    plan_id: int | None
    plan_name: str | None
    list_price: Decimal | None
    discount_percent: Decimal | None
    custom_price: Decimal | None
    price: Decimal | None
    paid_total: Decimal
    remaining_amount: Decimal | None
    payment_state: PaymentState


class SubscriptionOut(SubscriptionMoney):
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


class PaymentRowOut(BaseModel):
    """One payment, or a correction of one (`amount` < 0, `correction_of` set)."""

    payment_id: int
    amount: Decimal
    method: PaymentMethod
    note: str | None
    paid_at: UtcDateTime
    created_at: UtcDateTime
    recorded_by_name: str
    correction_of: int | None
    # What is left of this payment after its corrections; None for a correction.
    net_amount: Decimal | None


class NoteOut(BaseModel):
    note_id: int
    note: str
    created_at: UtcDateTime
    created_by_name: str


class NextPeriodOut(BaseModel):
    """The period a renewal would open today."""

    starts_on: date
    ends_on: date
    list_price: Decimal | None
    price: Decimal | None


class SubscriptionDetailOut(SubscriptionOut):
    """GET /subscriptions/{id}: the subscription, the member's make-up balance (TELAFI, on the
    account, not on the subscription) and the package's credit movements, newest first."""

    paid_marked_by_name: str | None  # who marked it paid (P3-L2); None while pending
    member_makeup_hours: int
    movements: list[CreditMovementOut]
    payments: list[PaymentRowOut]  # newest first
    notes: list[NoteOut]  # newest first; staff only
    renewal_discount_percent: Decimal | None
    renewal_price: Decimal | None
    renewal_requested: bool
    renews_subscription_id: int | None
    next_period: NextPeriodOut
    # How the member paid last time, to fill in the payment dialog.
    member_last_method: PaymentMethod | None


class MemberPayment(BaseModel):
    paid_at: UtcDateTime
    amount: Decimal  # negative: a correction
    method: PaymentMethod


class MemberSubscriptionMoney(SubscriptionMoney):
    """What the member sees about the money of one subscription: no notes, no staff names."""

    payments: list[MemberPayment]  # newest first
    renewal_amount: Decimal | None  # what the next period would cost today
