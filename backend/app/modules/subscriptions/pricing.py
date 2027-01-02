"""What a subscription costs and where its payment stands (#175). Pure rules, no database.

The server always calculates the final price itself; the client's figure is only a preview.
"""

import enum
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.modules.subscriptions.models import (
    DurationKind,
    PaymentStatus,
    Subscription,
    SubscriptionPlan,
)
from app.modules.subscriptions.periods import MIN_MONTH_DAYS, month_end

CENT = Decimal("0.01")
# A payment is late when it is not complete this many days after the subscription started.
PAYMENT_LATE_AFTER_DAYS = 3


class PaymentState(enum.StrEnum):
    ODENDI = "ODENDI"
    KISMI = "KISMI"
    ODEME_BEKLENIYOR = "ODEME_BEKLENIYOR"
    GECIKTI = "GECIKTI"


def payment_state(
    status: PaymentStatus, paid_total: Decimal, starts_on: date, today: date
) -> PaymentState:
    if status == PaymentStatus.ODENDI:
        return PaymentState.ODENDI
    if today > starts_on + timedelta(days=PAYMENT_LATE_AFTER_DAYS):
        return PaymentState.GECIKTI
    return PaymentState.KISMI if paid_total > 0 else PaymentState.ODEME_BEKLENIYOR


def final_price(
    list_price: Decimal, discount_percent: Decimal | None, custom_price: Decimal | None
) -> Decimal:
    if custom_price is not None:
        return custom_price.quantize(CENT, ROUND_HALF_UP)
    share = (100 - (discount_percent or Decimal(0))) / 100
    return (list_price * share).quantize(CENT, ROUND_HALF_UP)


def period_price(plan: SubscriptionPlan, starts_on: date, ends_on: date) -> Decimal:
    """The list price of a period: the plan price, or its share per day (a month = 30 days) when
    the dates are chosen."""
    if plan.duration_kind == DurationKind.AYLIK:
        return plan.price
    days = (ends_on - starts_on).days + 1
    return (plan.price * days / MIN_MONTH_DAYS).quantize(CENT, ROUND_HALF_UP)


@dataclass(frozen=True)
class NextPeriod:
    starts_on: date
    ends_on: date
    package_hours: int | None
    list_price: Decimal | None
    discount_percent: Decimal | None
    custom_price: Decimal | None
    price: Decimal | None  # None: an old subscription without a price


def next_period(old: Subscription, plan: SubscriptionPlan | None) -> NextPeriod:
    """The period that renews `old`: from the day after its end, one month for a monthly plan,
    otherwise as long as the old one. It costs the plan's price of today, with the discount or the
    price staff set for the next period, if any."""
    starts_on = old.ends_on + timedelta(days=1)
    if plan is not None and plan.duration_kind == DurationKind.AYLIK:
        ends_on = month_end(starts_on)
    else:
        ends_on = starts_on + (old.ends_on - old.starts_on)
    list_price = period_price(plan, starts_on, ends_on) if plan is not None else None
    if list_price is not None:
        price = final_price(list_price, old.renewal_discount_percent, old.renewal_price)
    else:
        price = old.renewal_price
    return NextPeriod(
        starts_on=starts_on,
        ends_on=ends_on,
        package_hours=plan.package_hours if plan is not None else old.package_hours,
        list_price=list_price,
        discount_percent=old.renewal_discount_percent,
        custom_price=old.renewal_price,
        price=price,
    )
