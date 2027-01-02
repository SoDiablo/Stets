"""Reports (preview and PDF/Excel export) — request and response schemas (Pydantic).

Owner: Kusai (SoDiablo). Filled by: M2-KUS-06 (framework, export), M3-KUS-03 (real data).

Field names and shapes follow api-contracts §3, §3.2; Turkish messages (NFR-09).
"""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.core.time import UtcDateTime
from app.modules.reservations.service import ReservationStatus
from app.modules.subscriptions.service import PaymentStatus, SubscriptionState, SubscriptionType


class ReservationReportItem(BaseModel):
    reservation_id: int
    facility_name: str
    member_name: str
    starts_at: UtcDateTime
    ends_at: UtcDateTime
    status: ReservationStatus


class CollectionReportItem(BaseModel):
    month: date  # first day
    cash: Decimal
    card: Decimal
    transfer: Decimal
    collected: Decimal
    outstanding: Decimal


class SubscriptionReportItem(BaseModel):
    subscription_id: int
    member_name: str
    subscription_type: SubscriptionType
    facility_name: str | None
    starts_on: date
    ends_on: date
    remaining_hours: int | None
    state: SubscriptionState
    payment_status: PaymentStatus
