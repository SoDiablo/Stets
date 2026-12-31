"""Subscriptions — request schemas (Pydantic). Owner: Lina (P3-L1). Turkish messages (NFR-09).

Fixed-hour (SABIT_SAAT) subscriptions are opened together with their reservations from the
reservations side (reservations/fixed_slots.py), so they are not created through this schema.
"""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.subscriptions.models import SubscriptionType

PACKAGE_HOURS_REQUIRED = "Paket abonelikte aylık saat hakkı zorunludur."
PACKAGE_HOURS_ONLY_FOR_PACKAGE = "Saat hakkı yalnızca paket abonelikte girilir."
PERIOD_ORDER = "Bitiş tarihi başlangıç tarihinden önce olamaz."


class SubscriptionCreate(BaseModel):
    """A SINIRSIZ or PAKET subscription defined on a member's account (P3-L1, #125)."""

    model_config = ConfigDict(extra="forbid")

    member_user_id: int = Field(ge=1)
    subscription_type: Literal[SubscriptionType.SINIRSIZ, SubscriptionType.PAKET]
    starts_on: date
    ends_on: date
    # PAKET: hours of the period (database CHECK package_hours > 0).
    package_hours: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.ends_on < self.starts_on:
            raise ValueError(PERIOD_ORDER)
        if self.subscription_type == SubscriptionType.PAKET and self.package_hours is None:
            raise ValueError(PACKAGE_HOURS_REQUIRED)
        if self.subscription_type != SubscriptionType.PAKET and self.package_hours is not None:
            raise ValueError(PACKAGE_HOURS_ONLY_FOR_PACKAGE)
        return self
