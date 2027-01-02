"""Payments: requests and responses (P3-L2, #126; #175)."""

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.core.time import UtcDateTime
from app.modules.subscriptions.models import (
    PaymentMethod,
    PaymentStatus,
    SubscriptionStatus,
    SubscriptionType,
)
from app.modules.subscriptions.schemas import Money, SubscriptionMoney, Text500


class PaymentOut(BaseModel):
    """Payment state of one subscription after it was marked paid."""

    model_config = ConfigDict(from_attributes=True)

    subscription_id: int
    payment_status: PaymentStatus
    paid_at: UtcDateTime | None
    paid_marked_by: int | None


class PaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
    method: PaymentMethod
    paid_at: AwareDatetime | None = None  # empty = now
    note: Text500 | None = None


class CorrectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correct_amount: Money  # what was really received; 0 takes the payment back
    reason: Text500


class PaymentOverviewOut(SubscriptionMoney):
    """One row of the Ödemeler page."""

    subscription_id: int
    member_user_id: int
    member_name: str
    member_phone: str | None
    member_email: str
    subscription_type: SubscriptionType
    starts_on: date
    ends_on: date
    status: SubscriptionStatus
    days_since_start: int  # negative before the start
    days_late: int | None  # only when late
    last_paid_at: UtcDateTime | None
    last_method: PaymentMethod | None


class PaymentSummaryOut(BaseModel):
    collected_today: Decimal
    collected_month: Decimal
    outstanding_total: Decimal
    late_count: int
