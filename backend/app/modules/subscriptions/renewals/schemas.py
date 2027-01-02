"""Renewal request response (P3-L3, #127)."""

from datetime import date

from pydantic import BaseModel, ConfigDict

from app.modules.subscriptions.models import PaymentStatus, SubscriptionType


class RenewalOut(BaseModel):
    """The new period that the request opened."""

    model_config = ConfigDict(from_attributes=True)

    subscription_id: int
    renews_subscription_id: int
    subscription_type: SubscriptionType
    starts_on: date
    ends_on: date
    package_hours: int | None
    payment_status: PaymentStatus
