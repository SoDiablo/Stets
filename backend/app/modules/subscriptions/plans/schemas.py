"""Subscription plans: request and response schemas (#175). Turkish messages (NFR-09)."""

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.subscriptions.models import AvailabilityKind, DurationKind, SubscriptionType
from app.modules.subscriptions.schemas import INT_COLUMN_MAX

PlanName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
PlanPrice = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
Hours = Annotated[int, Field(ge=1, le=INT_COLUMN_MAX)]


class PlanCreate(BaseModel):
    """The type and the kind of duration never change afterwards."""

    model_config = ConfigDict(extra="forbid")

    name: PlanName
    subscription_type: SubscriptionType
    duration_kind: DurationKind
    package_hours: Hours | None = None
    price: PlanPrice
    description: Description | None = None
    availability_kind: AvailabilityKind = AvailabilityKind.SURESIZ
    available_from: date | None = None
    available_until: date | None = None


class PlanUpdate(BaseModel):
    """Only the fields that are sent change."""

    model_config = ConfigDict(extra="forbid")

    name: PlanName = ""
    package_hours: Hours | None = None
    price: PlanPrice = Decimal(0)
    description: Description | None = None
    is_active: bool = True
    availability_kind: AvailabilityKind = AvailabilityKind.SURESIZ
    available_from: date | None = None
    available_until: date | None = None


class PlanOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_ids: list[int] = Field(min_length=1, max_length=500)


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan_id: int
    name: str
    subscription_type: SubscriptionType
    duration_kind: DurationKind
    package_hours: int | None
    price: Decimal
    description: str | None
    is_active: bool
    sort_order: int
    availability_kind: AvailabilityKind
    available_from: date | None
    available_until: date | None
    is_offered: bool  # active and inside its offer period today


class QuoteOut(BaseModel):
    """What the form fills in by itself once a card and a start day are chosen."""

    starts_on: date
    ends_on: date
    days: int
    list_price: Decimal
