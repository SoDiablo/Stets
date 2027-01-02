"""Where a subscription stands on a given day, from its dates only. Owner: Lina (P3-L1).

Approved scope (KAPSAM.md decision 7, #127): a subscription is valid from `starts_on` to
`ends_on` (both included); after `ends_on` comes a grace period of `grace_days` days (5 by
default); if it is not renewed by then, the subscription closes. Closing the row (status KAPANDI)
is the daily job of P3-L3 (#127); until that job runs, a subscription past its grace period may
still have the status AKTIF, so readers must check the dates as well.

This is plain date arithmetic: calendar dates, no "one month = 30 days" assumption. Whether a
subscription may be *used* in each state is decided by the callers.
"""

import enum
from datetime import date, timedelta


class SubscriptionPeriod(enum.StrEnum):
    BASLAMADI = "BASLAMADI"  # starts after the day
    GECERLI = "GECERLI"  # starts_on <= day <= ends_on
    EK_SURE = "EK_SURE"  # in the grace period: ends_on < day <= ends_on + grace_days
    BITTI = "BITTI"  # past the grace period: closes (decision 7)


def grace_ends_on(ends_on: date, grace_days: int) -> date:
    """The last day of the grace period (the day after `ends_on` is grace day 1)."""
    return ends_on + timedelta(days=grace_days)


def period_on(starts_on: date, ends_on: date, grace_days: int, day: date) -> SubscriptionPeriod:
    if day < starts_on:
        return SubscriptionPeriod.BASLAMADI
    if day <= ends_on:
        return SubscriptionPeriod.GECERLI
    if day <= grace_ends_on(ends_on, grace_days):
        return SubscriptionPeriod.EK_SURE
    return SubscriptionPeriod.BITTI


def next_period_dates(starts_on: date, ends_on: date) -> tuple[date, date]:
    """The period a renewal opens: from the day after the end, as many days as the old one."""
    first = ends_on + timedelta(days=1)
    return first, first + (ends_on - starts_on)
